"""Delayed-quote poller for the S&P 500 + the live watchlist.

One round = one EODHD `real-time` request per batch of ~20 symbols, costing one API call
per symbol. Rounds run every 5 minutes through the regular session (09:30-16:00 ET)
plus one closing round at 16:20 ET, when the 15-20 minute delayed feed has caught up
with the close. Before each round the daily budget is checked (see budget.py): above
the slow line rounds drop to every 15 minutes, above the stop line polling ends for the
day so the evening download and sentiment refresh always have calls left.

Exchange holidays are not hard-coded: once the delayed feed should have caught up
(09:50 ET), a SPY quote still dated a previous day means the market is closed today.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import time
from zoneinfo import ZoneInfo

import pandas as pd

from ..redact import hide_tokens
from .budget import BudgetGuard, Pace
from .movers import batches, parse_quotes, vendor_symbol

ET = ZoneInfo("America/New_York")
OPEN = dt.time(9, 30)
CLOSE = dt.time(16, 0)
CLOSING_ROUND = dt.time(16, 20)
HOLIDAY_CHECK_AFTER = dt.time(9, 50)
BASE = "https://eodhd.com/api/real-time"

log = logging.getLogger("live_poll")


def round_times(day: dt.date, every_minutes: int = 5) -> list[dt.datetime]:
    """Scheduled round times for a session day, in ET."""
    t = dt.datetime.combine(day, OPEN, tzinfo=ET)
    end = dt.datetime.combine(day, CLOSE, tzinfo=ET)
    out = []
    while t <= end:
        out.append(t)
        t += dt.timedelta(minutes=every_minutes)
    out.append(dt.datetime.combine(day, CLOSING_ROUND, tzinfo=ET))
    return out


def next_round(now: dt.datetime, every_minutes: int = 5,
               pace: Pace = Pace.NORMAL, slow_minutes: int = 15,
               after: dt.datetime | None = None) -> dt.datetime | None:
    """The next round at or after `now` (ET day of `now`), or None when the day is done.
    Slow pace keeps only rounds on the slow grid (and the closing round). `after` is the
    last round already run: a slot is never run twice (a round takes seconds, so without it
    the 30-second grace re-ran the same slot until the grace expired)."""
    local = now.astimezone(ET)
    for t in round_times(local.date(), every_minutes):
        if t < local.replace(microsecond=0) - dt.timedelta(seconds=30):
            continue
        if after is not None and t <= after:
            continue
        if pace is Pace.SLOW and t.time() != CLOSING_ROUND:
            mins = (t.hour * 60 + t.minute) - (OPEN.hour * 60 + OPEN.minute)
            if mins % slow_minutes:
                continue
        return t
    return None


def fetch_round(session, token: str, tickers: list[str], batch_size: int = 20,
                retries: int = 2, timeout: float = 60) -> tuple[pd.DataFrame, int, list[str]]:
    """Poll every ticker once. Returns (quotes, api_calls_spent, failed_batches_first_symbols).
    A failing batch is retried, then skipped — one bad batch never loses the round."""
    polled_at = time.time()
    rows, calls, failed = [], 0, []
    for b in batches(tickers, batch_size):
        syms = [vendor_symbol(t) for t in b]
        params = {"api_token": token, "fmt": "json"}
        if len(syms) > 1:
            params["s"] = ",".join(syms[1:])
        for attempt in range(retries + 1):
            try:
                with hide_tokens():
                    r = session.get(f"{BASE}/{syms[0]}", params=params, timeout=timeout)
                    calls += len(syms)          # metered per symbol, success or not
                    r.raise_for_status()
                j = r.json()
                rows += j if isinstance(j, list) else [j]
                break
            except Exception as e:              # noqa: BLE001
                if attempt == retries:
                    log.warning("batch %s failed: %s", b[0], e)
                    failed.append(b[0])
                else:
                    time.sleep(1.0 + attempt)
    q = parse_quotes(rows, polled_at)
    # vendor spells share classes with a hyphen; map back to our tickers
    back = {vendor_symbol(t)[:-3]: t for t in tickers}
    q["ticker"] = q["ticker"].map(lambda t: back.get(t, t))
    return q, calls, failed


def is_holiday(quotes: pd.DataFrame, now: dt.datetime, benchmark: str = "SPY") -> bool:
    """True when, past the catch-up time, the benchmark's quote is not dated today."""
    local = now.astimezone(ET)
    if local.time() < HOLIDAY_CHECK_AFTER:
        return False
    row = quotes[quotes["ticker"] == benchmark]
    if row.empty or not math.isfinite(row["ts"].iloc[0]):
        return False                            # no evidence either way
    qday = dt.datetime.fromtimestamp(float(row["ts"].iloc[0]), ET).date()
    return qday < local.date()


def guard_pace(guard: BudgetGuard, used: int, round_cost: int) -> Pace:
    """Pace for the next round, also stopping when the round itself would cross the line."""
    p = guard.pace(used)
    if p is not Pace.STOP and not guard.can_spend(used, round_cost):
        return Pace.STOP
    return p
