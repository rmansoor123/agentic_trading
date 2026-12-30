"""Real-time quotes for every index member, asked for only while someone looks at the page.

Schwab's read-only market data (`barstore.schwab.client`, GET /marketdata/v1/quotes) returns 400 symbols a request, so the
3,000 stocks of all seven index funds take eight requests and about four seconds. One answer is shared by every fund and
kept for `KEEP` seconds. Nothing is stored."""
from __future__ import annotations

import datetime as dt
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from barstore.market_calendar import ET, session_close

CHUNK, KEEP, RETRY = 400, 45, 30


def to_frame(raw: dict) -> pd.DataFrame:
    """ticker -> last (any session), regular (last price of the regular session), prev (previous close), day (ET date of the last trade)."""
    rows = {}
    for symbol, v in raw.items():
        q = v.get("quote") if isinstance(v, dict) else None
        if not q or not q.get("tradeTime"):
            continue
        rows[symbol.replace("/", "-")] = {"last": q.get("lastPrice"), "regular": (v.get("regular") or {}).get("regularMarketLastPrice"), "prev": q.get("closePrice"),
                                          "day": dt.datetime.fromtimestamp(q["tradeTime"] / 1000, ET).date().isoformat(), "at": q["tradeTime"] / 1000}
    f = pd.DataFrame.from_dict(rows, orient="index", columns=["last", "regular", "prev", "day", "at"])
    return f.astype({"last": float, "regular": float, "prev": float, "at": float})


def phase(now: dt.datetime) -> str:
    """'before', 'open' or 'after' the regular session; 'closed' on a day without one."""
    now = now.astimezone(ET)
    close = session_close(now.date())
    if close is None:
        return "closed"
    return "before" if now.time() < dt.time(9, 30) else "open" if now < close else "after"


class LiveQuotes:
    def __init__(self, client=None, clock=time.time):
        self._client, self.clock, self._lock = client, clock, threading.Lock()
        self._at, self._names, self._frame, self._failed, self._why = 0.0, frozenset(), pd.DataFrame(), 0.0, ""

    def _market_data(self, data_dir: str):
        if self._client is None:
            from barstore.schwab import client as schwab
            self._client = schwab.MarketData(schwab.Credentials.from_env(), schwab.TokenStore(data_dir))
        return self._client

    def get(self, names, data_dir: str) -> tuple[pd.DataFrame, float]:
        """(quotes, when they were read). Raises RuntimeError with a plain reason when there are none to be had."""
        names = frozenset(names)
        with self._lock:                             # one reader at a time; the others get its answer
            if names <= self._names and self.clock() - self._at < KEEP:
                return self._frame, self._at
            if self.clock() - self._failed < RETRY:
                raise RuntimeError(self._why)
            symbols = sorted(n.replace("-", "/") for n in names)
            chunks = [symbols[i:i + CHUNK] for i in range(0, len(symbols), CHUNK)]

            def ask(chunk):
                return md.get("quotes", {"symbols": ",".join(chunk), "fields": "quote,regular", "indicative": "false"})
            try:
                md = self._market_data(data_dir)
                raw = ask(chunks[0])                 # alone first: it renews the access token when due
                with ThreadPoolExecutor(3) as ex:
                    for part in ex.map(ask, chunks[1:]):
                        raw.update(part)
            except Exception as e:                   # noqa: BLE001 — the page falls back to the last close
                self._failed = self.clock()
                self._why = "The Schwab login has expired" if type(e).__name__ == "SchwabAuthError" else "Schwab's live prices are not answering"
                raise RuntimeError(self._why) from e
            self._frame, self._at, self._names = to_frame(raw), self.clock(), names
            return self._frame, self._at
