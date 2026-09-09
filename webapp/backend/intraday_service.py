"""Live intraday service: consumes a feed, runs signals, journals + streams leads.

Pure domain logic lives in barstore.intraday; this owns the async lifecycle, the
watchlist funnel, SSE pub/sub, and the human-gated purge.
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import json
import os

from barstore.store.barstore import BarStore
from barstore import sessions
from barstore.config import load_config
from barstore.intraday.feed import ReplayFeed, LiveFeed, bars_to_ticks
from barstore.intraday.state import IntradayState
from barstore.intraday.signals import (SignalContext, SignalEngine, LevelCross,
                                       OpeningRangeBreakout, VWAPMomentum, VolumeSurge)
from barstore.intraday.leads import IntradayLeadJournal
from barstore.intraday.watchlist import select_watchlist
from barstore.intraday.session import MarketState, market_state, is_late_start, next_open

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")


class IntradayService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.journal = IntradayLeadJournal(os.path.join(data_dir, "intraday_leads.parquet"))
        try:
            self.intraday_cfg = load_config(_CONFIG_PATH).intraday or {}
        except Exception:                            # noqa: BLE001
            self.intraday_cfg = {}
        self.running = False
        self.source: str | None = None
        self.watchlist: list[str] = []
        self._states: dict[str, IntradayState] = {}
        self._engines: dict[str, SignalEngine] = {}
        self._ctx: dict[str, SignalContext] = {}
        self._prices: dict[str, dict] = {}
        self._subscribers: set[asyncio.Queue] = set()
        self._task: asyncio.Task | None = None
        self.late_start = False              # connected after the opening range closed
        self._last_tick_ts: float | None = None   # wall clock of the last tick received

    # ---- watchlist / context -------------------------------------------
    def _report_recs(self) -> dict[str, dict]:
        cache = os.path.join(self.data_dir, "cache", "latest.json")
        if not os.path.exists(cache):
            return {}
        as_of = json.load(open(cache)).get("as_of")
        rep = os.path.join(self.data_dir, "cache", f"daily_report_{as_of}.json")
        if not as_of or not os.path.exists(rep):
            return {}
        return {r["ticker"]: r for r in json.load(open(rep)).get("recommendations", [])}

    def _seed_watchlist(self, n: int) -> list[str]:
        """Most-liquid common stocks. Deliberately independent of the daily score — see
        barstore.intraday.watchlist for why."""
        try:
            sec = self.store._read_table("securities")[
                ["ticker", "type", "market_cap"]]
            leads_path = os.path.join(self.data_dir, "scored_leads.parquet")
            import pandas as pd
            liq = pd.read_parquet(leads_path)[["ticker", "dollar_volume", "current_price"]]
            universe = sec.merge(liq, on="ticker", how="inner")
        except Exception:                       # noqa: BLE001 — no universe → no watchlist
            return []
        g = self.intraday_cfg.get("universe", {}) or {}
        return select_watchlist(
            universe, n=n,
            min_market_cap=float(g.get("min_market_cap", 300e6)),
            min_dollar_volume=float(g.get("min_dollar_volume", 5e6)),
            min_price=float(g.get("min_price", 5.0)))

    def _avg_daily_volume(self, ticker: str) -> float:
        bars = self.store._read_table("bars")
        v = bars[bars["ticker"] == ticker].sort_values("date").tail(20)["volume"]
        return float(v.mean()) if len(v) else 0.0

    def _init_ticker(self, ticker: str, recs: dict) -> None:
        orm = int(self.intraday_cfg.get("opening_range_minutes", 30))
        self._states[ticker] = IntradayState(ticker, opening_range_minutes=orm)
        self._engines[ticker] = SignalEngine(
            [LevelCross(), OpeningRangeBreakout(), VWAPMomentum(), VolumeSurge()])
        r = recs.get(ticker, {})
        self._ctx[ticker] = SignalContext(
            entry=r.get("current_price"), stop=r.get("stop"), target=r.get("target"),
            avg_daily_volume=self._avg_daily_volume(ticker), params=self.intraday_cfg,
            anchored_to_open=not self.late_start)

    # ---- lifecycle ------------------------------------------------------
    def _build_feed(self, source: str):
        if source == "live":
            return LiveFeed(os.environ.get("EODHD_API_TOKEN", ""), self.watchlist)
        bars = self.store._read_table("bars")
        recent = bars[bars["ticker"].isin(self.watchlist)]
        # Genuinely the last SESSION: replaying a market holiday would feed a handful
        # of junk prints as if they were a trading day.
        last = sessions.last_session(bars)
        last_dates = [last] if last else sorted(recent["date"].unique())[-1:]
        recent = recent[recent["date"].isin(last_dates)]
        speed = float(self.intraday_cfg.get("replay_speed", 60))
        return ReplayFeed(bars_to_ticks(recent), speed=speed)

    async def start(self, source: str = "replay", watchlist: list[str] | None = None) -> dict:
        if self.running:
            return self.status()
        self.source = source
        orm = int(self.intraday_cfg.get("opening_range_minutes", 30))
        self.late_start = is_late_start(_dt.datetime.now(_dt.timezone.utc), orm)
        self._last_tick_ts = None
        n = int(self.intraday_cfg.get("watchlist_size", 25))
        self.watchlist = watchlist if watchlist is not None else self._seed_watchlist(n)
        recs = self._report_recs()
        self._states, self._engines, self._ctx, self._prices = {}, {}, {}, {}
        for t in self.watchlist:
            self._init_ticker(t, recs)
        feed = self._build_feed(source)
        self.running = True
        self._task = asyncio.create_task(self._consume(feed))
        return self.status()

    async def stop(self) -> dict:
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):   # noqa: BLE001
                pass
            self._task = None
        return self.status()

    async def _consume(self, feed) -> None:
        try:
            async for tick in feed.stream():
                if not self.running:
                    break
                st = self._states.get(tick.ticker)
                if st is None:
                    continue
                st.update(tick)
                self._last_tick_ts = _dt.datetime.now(_dt.timezone.utc).timestamp()
                self._prices[tick.ticker] = {"price": tick.price, "vwap": st.vwap,
                                             "day_volume": st.day_volume}
                for lead in self._engines[tick.ticker].on_tick(st, self._ctx[tick.ticker]):
                    self.journal.append(lead)
                    await self._publish({"type": "lead", **lead.to_row()})
                await self._publish({"type": "price", "ticker": tick.ticker, **self._prices[tick.ticker]})
        except asyncio.CancelledError:
            pass
        finally:
            self.running = False

    # ---- SSE pub/sub ----------------------------------------------------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    async def _publish(self, evt: dict) -> None:
        for q in list(self._subscribers):
            try:
                q.put_nowait(evt)
            except asyncio.QueueFull:
                pass

    # ---- reads / controls ----------------------------------------------
    _STALL_SECONDS = 60.0

    def _is_stalled(self) -> bool:
        """Connected but silent — distinguishes a dead feed from a quiet one on screen."""
        if not self.running or self._last_tick_ts is None:
            return False
        now = _dt.datetime.now(_dt.timezone.utc).timestamp()
        return (now - self._last_tick_ts) > self._STALL_SECONDS

    def status(self) -> dict:
        now = _dt.datetime.now(_dt.timezone.utc)
        ms = market_state(now)
        return {"running": self.running, "source": self.source,
                "watchlist": list(self.watchlist),
                "prices": self._prices, "leads": len(self.journal.load()),
                "market_state": ms.value,
                "can_connect": ms is MarketState.OPEN,
                "next_open": next_open(now).isoformat(),
                "late_start": self.late_start,
                "open_anchored_signals_armed": not self.late_start,
                "stalled": self._is_stalled()}

    def set_watchlist(self, add: list[str] | None = None, remove: list[str] | None = None) -> dict:
        recs = self._report_recs()
        for t in (add or []):
            if t not in self.watchlist:
                self.watchlist.append(t)
                self._init_ticker(t, recs)
        for t in (remove or []):
            if t in self.watchlist:
                self.watchlist.remove(t)
                self._states.pop(t, None); self._engines.pop(t, None)
                self._ctx.pop(t, None); self._prices.pop(t, None)
        return {"watchlist": list(self.watchlist)}

    def todays_leads(self) -> list[dict]:
        return self.journal.load().to_dict("records")

    def purge_today(self) -> dict:
        today = _dt.date.today().isoformat()
        path = os.path.join(self.data_dir, "intraday", f"{today}.parquet")
        removed = os.path.exists(path)
        if removed:
            os.remove(path)
        self._states.clear(); self._prices.clear()
        return {"purged": True, "removed_buffer": removed}
