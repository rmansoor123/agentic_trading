"""Live market movers — which S&P 500 names are moving the index right now.

Reads the day's delayed-quote polls (written by scripts/live_poll.py into the temporary
`data/live_tmp/<day>/`), the latest SPY holdings snapshot for weights and sectors, the
20-day average daily volume from the bar store, and — when the live stream is running —
its fresher prices. The math is in barstore.intraday.movers.
"""
from __future__ import annotations

import datetime as dt
import json
import os

import duckdb
import pandas as pd

from barstore.intraday import live_tmp
from barstore.intraday.movers import compute_movers, quote_view

_ADV_DAYS = 20


class MoversService:
    def __init__(self, data_dir: str, intraday=None):
        self.data_dir = data_dir
        self.intraday = intraday
        self._adv_key: tuple | None = None
        self._adv: dict[str, float] = {}
        self._prev_key: tuple | None = None
        self._prev: dict[str, float] = {}

    # ---- inputs --------------------------------------------------------------
    def holdings(self) -> pd.DataFrame:
        p = os.path.join(self.data_dir, "market_map", "spy_holdings.parquet")
        if not os.path.exists(p):
            return pd.DataFrame(columns=["ticker", "name", "sector", "weight"])
        h = pd.read_parquet(p)
        return h[h["snapshot_date"] == h["snapshot_date"].max()].reset_index(drop=True)

    def polls(self, day: str) -> pd.DataFrame:
        return live_tmp.read_parts(live_tmp.polls_dir(self.data_dir, day))

    def adv(self, tickers: list[str], day: str) -> dict[str, float]:
        """Average daily volume over the 20 sessions before `day`, cached until the bar
        store changes (today's own bar, once stored, must not dilute its baseline)."""
        path = os.path.join(self.data_dir, "bars.parquet")
        if not os.path.exists(path) or not tickers:
            return {}
        key = (os.path.getmtime(path), day, tuple(sorted(tickers)))
        if key != self._adv_key:
            df = duckdb.execute(f"""
                select ticker, avg(volume) as adv from (
                  select ticker, volume,
                         row_number() over (partition by ticker order by date desc) as rn
                  from read_parquet(?) where ticker in (select unnest(?)) and date < ?)
                where rn <= {_ADV_DAYS} group by ticker""", [path, list(tickers), day]).df()
            self._adv = dict(zip(df["ticker"], df["adv"].astype(float)))
            self._adv_key = key
        return self._adv

    def prev_closes(self, tickers: list[str], day: str) -> dict[str, float]:
        """Each ticker's last stored close before `day` — the authoritative previous close.

        The vendor's own `previousClose` is right during the session but rolls over to the
        day's close once the session ends (observed 2026-12-17: SPY 718.95 vs the true
        696.15), which would turn the closing round into a near-zero "move"."""
        path = os.path.join(self.data_dir, "bars.parquet")
        if not os.path.exists(path) or not tickers:
            return {}
        key = (os.path.getmtime(path), day, tuple(sorted(tickers)))
        if key != self._prev_key:
            df = duckdb.execute("""
                select ticker, arg_max(close, date) as prev_close from read_parquet(?)
                where ticker in (select unnest(?)) and date < ? group by ticker""",
                [path, list(tickers), day]).df()
            self._prev = dict(zip(df["ticker"], df["prev_close"].astype(float)))
            self._prev_key = key
        return self._prev

    def curve(self) -> list[float] | None:
        p = os.path.join(self.data_dir, "intraday_hist", "_volume_curve.json")
        try:
            return json.load(open(p)).get("curve")
        except (OSError, ValueError):
            return None

    def poll_status(self, day: str) -> dict:
        try:
            return json.load(open(live_tmp.poll_status_path(self.data_dir, day)))
        except (OSError, ValueError):
            return {}

    # ---- views ---------------------------------------------------------------
    def movers(self, now: dt.datetime | None = None, top: int = 10) -> dict:
        now = now or dt.datetime.now(dt.timezone.utc)
        day = live_tmp.et_date(now)
        h = self.holdings()
        q = self.polls(day)
        stream = self.intraday.stream_prices() if self.intraday is not None else {}
        wl = list(self.intraday.watchlist) if self.intraday is not None else []
        tickers = sorted(set(h["ticker"]) | set(wl))
        adv = self.adv(tickers, day)
        if q is not None and not q.empty:
            prev = self.prev_closes(tickers, day)
            q = q.assign(prev_close=q["ticker"].map(prev).fillna(q["prev_close"]))
        curve = self.curve()
        out = compute_movers(h, q, day, adv=adv, curve=curve, stream=stream, top=top)
        out["day"] = day
        out["poll"] = self.poll_status(day)
        out["watchlist"] = self._watchlist_view(wl, q, day, adv, curve, stream)
        return out

    def _watchlist_view(self, wl, q, day, adv, curve, stream) -> dict:
        """Day change and full-market (consolidated) volume for the watchlist names, from
        the same delayed quotes — the stream alone has no previous close and only one
        exchange's volume."""
        if not wl or q is None or q.empty:
            return {}
        return quote_view(q[q["ticker"].isin(wl)], day, adv=adv, curve=curve, stream=stream)
