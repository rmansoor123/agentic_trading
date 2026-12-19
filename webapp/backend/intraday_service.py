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
from barstore.intraday.session import (MarketState, market_state, is_late_start, next_open,
                                       session_bounds)
from barstore.intraday.watchlist_store import WatchlistStore, WatchlistFull, DEFAULT_CAP
from barstore.intraday import live_tmp
from barstore.intraday.feed import Tick

_REPO = os.path.join(os.path.dirname(__file__), "..", "..")
_CONFIG_PATH = os.path.join(_REPO, "config.yaml")
SEED_WATCHLIST = os.path.join(_REPO, "config", "live_watchlist.json")
# A restored spill that starts this close to the open counts as having seen the open.
_OPEN_GRACE_SECONDS = 120


class IntradayService:
    def __init__(self, data_dir: str, watchlist_path: str | None = None,
                 seed_path: str | None = SEED_WATCHLIST):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.journal = IntradayLeadJournal(os.path.join(data_dir, "intraday_leads.parquet"))
        try:
            self.intraday_cfg = load_config(_CONFIG_PATH).intraday or {}
        except Exception:                            # noqa: BLE001
            self.intraday_cfg = {}
        # the user's saved list (edited from the Live page); see watchlist_store
        self.saved = WatchlistStore(
            watchlist_path or os.path.join(data_dir, "live_watchlist.json"),
            seed_path=seed_path, cap=int(self.intraday_cfg.get("watchlist_cap", DEFAULT_CAP)))
        live_tmp.purge(data_dir)                     # yesterday's live data never survives
        self.running = False
        self.source: str | None = None
        self.watchlist: list[str] = self.saved.tickers()
        self._feed = None
        self._spill: live_tmp.TickSpill | None = None
        self.restored_ticks = 0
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
            self._feed = LiveFeed(os.environ.get("EODHD_API_TOKEN", ""), self.watchlist)
            return self._feed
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
        now = _dt.datetime.now(_dt.timezone.utc)
        orm = int(self.intraday_cfg.get("opening_range_minutes", 30))
        self._last_tick_ts = None
        n = int(self.intraday_cfg.get("watchlist_size", 25))
        if watchlist is not None:                    # a one-session override, not saved
            self.watchlist = list(watchlist)
        else:
            self.watchlist = self.saved.tickers() or self._seed_watchlist(n)
        # Live data for today survives a restart via the spill (see live_tmp); replay
        # is a test harness and never touches it.
        restore = None
        self._spill = None
        if source == "live":
            self._spill = live_tmp.TickSpill(self.data_dir)
            restore = self._spill.load(live_tmp.et_date(now))
        self.late_start = is_late_start(now, orm) and not self._saw_open(restore, now)
        recs = self._report_recs()
        self._states, self._engines, self._ctx, self._prices = {}, {}, {}, {}
        for t in self.watchlist:
            self._init_ticker(t, recs)
        self.restored_ticks = self._replay_restore(restore)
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

    @staticmethod
    def _saw_open(restore, now: _dt.datetime) -> bool:
        """Whether today's spill already holds the opening range (a mid-day restart)."""
        if restore is None or restore.empty:
            return False
        reg = restore[restore["market_state"] == "regular"]
        if reg.empty:
            return False
        open_ts, _ = session_bounds(now)
        return float(reg["ts"].min()) <= open_ts.timestamp() + _OPEN_GRACE_SECONDS

    def _replay_restore(self, restore) -> int:
        """Rebuild state from today's spilled ticks. Signal engines see the ticks too, so
        their own memory (crossing counts, fired levels) is right — but the leads they
        emit are dropped: those were journaled the first time round."""
        if restore is None or restore.empty:
            return 0
        n = 0
        for r in restore.itertuples(index=False):
            st = self._states.get(r.ticker)
            if st is None:
                continue
            tick = Tick(r.ticker, float(r.ts), float(r.price), float(r.volume), str(r.market_state))
            st.update(tick)
            self._engines[r.ticker].on_tick(st, self._ctx[r.ticker])
            self._prices[r.ticker] = self._price_row(st, tick)
            n += 1
        return n

    async def _consume(self, feed) -> None:
        try:
            async for tick in feed.stream():
                if not self.running:
                    break
                st = self._states.get(tick.ticker)
                if st is None:
                    continue
                if self._spill is not None:
                    self._spill.add(tick)
                st.update(tick)
                self._last_tick_ts = _dt.datetime.now(_dt.timezone.utc).timestamp()
                self._prices[tick.ticker] = self._price_row(st, tick)
                for lead in self._engines[tick.ticker].on_tick(st, self._ctx[tick.ticker]):
                    self.journal.append(lead)
                    await self._publish({"type": "lead", **lead.to_row()})
                await self._publish({"type": "price", "ticker": tick.ticker, **self._prices[tick.ticker]})
        except asyncio.CancelledError:
            pass
        finally:
            if self._spill is not None:
                try:
                    self._spill.flush()
                except Exception:                      # noqa: BLE001
                    pass
            self.running = False

    @staticmethod
    def _price_row(st, tick) -> dict:
        nb = st.net_buying
        return {"price": tick.price, "vwap": st.vwap, "day_volume": st.day_volume,
                "ts": tick.ts, "net_buy": nb.net, "net_buy_ratio": nb.ratio}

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
                "saved_watchlist": self.saved.items(),
                "watchlist_cap": self.saved.cap,
                "restored_ticks": self.restored_ticks,
                "prices": self._prices, "leads": len(self.journal.load()),
                "market_state": ms.value,
                "can_connect": ms is MarketState.OPEN,
                "next_open": next_open(now).isoformat(),
                "late_start": self.late_start,
                "open_anchored_signals_armed": not self.late_start,
                "stalled": self._is_stalled()}

    def set_watchlist(self, add: list[str] | None = None, remove: list[str] | None = None,
                      group: str = "stocks") -> dict:
        """Edit the saved list and the running session together. Raises WatchlistFull
        (nothing changed) when the adds would pass the cap. A live socket is resubscribed
        in place — no reconnect, no lost state for the names that stay."""
        add = [str(t).strip().upper() for t in (add or []) if str(t).strip()]
        remove = [str(t).strip().upper() for t in (remove or []) if str(t).strip()]
        after = [t for t in self.watchlist if t not in remove]
        new = [t for t in dict.fromkeys(add) if t not in after]
        if len(after) + len(new) > self.saved.cap:
            raise WatchlistFull(f"live watchlist is capped at {self.saved.cap} symbols "
                                f"(EODHD real-time limit); {len(after)} used, "
                                f"cannot add {len(new)} more")
        self.saved.remove(remove)
        self.saved.add(add, group=group)
        recs = self._report_recs()
        for t in remove:
            if t in self.watchlist:
                self.watchlist.remove(t)
                self._states.pop(t, None); self._engines.pop(t, None)
                self._ctx.pop(t, None); self._prices.pop(t, None)
        for t in new:
            self.watchlist.append(t)
            self._init_ticker(t, recs)
        if self.running and self._feed is not None and (new or remove):
            try:
                asyncio.get_running_loop().create_task(
                    self._feed.resubscribe(add=new, remove=remove))
            except RuntimeError:                       # no loop (sync caller): list only
                self._feed.symbols = list(self.watchlist)
        return {"watchlist": list(self.watchlist), "saved_watchlist": self.saved.items(),
                "watchlist_cap": self.saved.cap}

    def stream_prices(self) -> dict[str, dict]:
        """Latest stream price per ticker (for the movers panel)."""
        return {t: {"price": p.get("price"), "ts": p.get("ts")} for t, p in self._prices.items()}

    def net_buying(self, max_points: int = 78) -> dict[str, dict]:
        """Per watchlist ticker: tick-rule buy/sell volume since the open, net / total,
        and the cumulative net line by minute (for the Live page's sparkline). Live,
        on-stream data only (one venue); temporary like every live tick."""
        out = {}
        for t, st in self._states.items():
            nb = st.net_buying
            out[t] = {"buy": nb.buy, "sell": nb.sell, "net": nb.net, "ratio": nb.ratio,
                      "points": nb.points(max_points)}
        return out

    def todays_leads(self) -> list[dict]:
        return self.journal.load().to_dict("records")

    def purge_today(self) -> dict:
        today = _dt.date.today().isoformat()
        path = os.path.join(self.data_dir, "intraday", f"{today}.parquet")
        removed = os.path.exists(path)
        if removed:
            os.remove(path)
        et_today = live_tmp.et_date(_dt.datetime.now(_dt.timezone.utc))
        removed = live_tmp.purge_day(self.data_dir, et_today) or removed
        self._states.clear(); self._prices.clear()
        return {"purged": True, "removed_buffer": removed}
