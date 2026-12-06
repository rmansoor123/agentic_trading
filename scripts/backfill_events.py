"""One-time backfill of earnings, insider and sentiment history (signal lab Phase 2).

Budgeted and resumable. Before each request it checks what the account has left today
and stops before cutting into `--reserve` (kept for the nightly jobs). Tickers are
recorded as covered only once their whole history is stored, so the next run continues
where this one stopped. Tickers with truncated histories at the 31-day boundary are
also marked in the separate 'insider_truncated' table for visibility. Run it again on
later days until every table reports complete. A table that finishes is recorded as
complete (EventStore.mark_complete); the signal lab scores only complete tables. The
weekly job runs this too: it refetches the earnings calendar and backfills new listings.

Costs (measured 2026-12-06): earnings calendar 1 call per request (one year per
request), insider 10 per request, sentiment 5 per ticker. A full run is ~85k calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/backfill_events.py \
        [--reserve 20000] [--only earnings,insider,sentiment] [--min-market-cap 1e10]
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter          # noqa: E402
from barstore.events.tables import EventStore             # noqa: E402
from barstore.store.barstore import BarStore              # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("backfill_events")

COST = {"earnings": 1, "insider": 10, "sentiment": 5}
EARNINGS_FROM = "2010-01-01"
INSIDER_FROM = "2010-01-01"
SENTIMENT_FROM = "2020-06-01"     # vendor coverage is thin before 2021; 7 months of warm-up
TICKERS_SINCE = "2012-06-01"      # traded inside the lab's 13-year window + warm-up
INSIDER_LIMIT = 1000


class Budget:
    """Spends API calls only while today's usage stays below limit - reserve. Re-reads
    the account's usage after every `recheck_calls` calls spent, so other jobs are
    accounted for."""

    def __init__(self, adapter, reserve: int, recheck_calls: int = 1000):
        self.adapter, self.reserve, self.recheck_calls = adapter, reserve, recheck_calls
        self._refresh()

    def _refresh(self) -> None:
        used, limit = self.adapter.api_usage()
        self.left = limit - self.reserve - used
        self._since = 0

    def spend(self, cost: int) -> bool:
        if self._since >= self.recheck_calls:
            self._refresh()
        if self.left < cost:
            return False
        self.left -= cost
        self._since += cost
        return True


def target_tickers(store, since: str, min_market_cap: float = 0.0) -> list[str]:
    """Common stocks with a bar on or after `since`, most traded first (mean dollar volume
    over each ticker's last 20 bars), so an interrupted backfill covers the names that
    matter most. `min_market_cap` keeps only names at least that large today (current
    vendor market cap) — a quota choice: the lab then judges event signals on today's
    large caps until the floor is lowered and the rest is backfilled."""
    secs = store._read_table("securities")
    secs = secs[secs["type"] == "common"]
    if min_market_cap > 0:
        secs = secs[secs["market_cap"].fillna(0) >= min_market_cap]
    common = set(secs["ticker"])
    bars = store._read_table("bars")[["ticker", "date", "close", "volume"]]
    bars = bars[bars["ticker"].isin(common)]
    last = bars.groupby("ticker")["date"].max()
    keep = set(last[last >= since].index)
    recent = bars[bars["ticker"].isin(keep)].sort_values("date").groupby("ticker").tail(20)
    dv = (recent["close"] * recent["volume"]).groupby(recent["ticker"]).mean()
    return dv.sort_values(ascending=False, kind="stable").index.tolist()


def backfill_earnings(es, adapter, budget, start: str, end: str) -> bool:
    y0, y1 = int(start[:4]), int(end[:4])
    for y in range(y0, y1 + 1):
        a = start if y == y0 else f"{y}-01-01"
        b = end if y == y1 else f"{y}-12-31"
        if not budget.spend(COST["earnings"]):
            return False
        n = es.upsert("earnings", adapter.fetch_earnings_calendar(a, b))
        log.info("earnings %s..%s: %d new rows", a, b, n)
    return True


def _insider_window(adapter, budget, ticker: str, start: str, end: str):
    """All filings for `ticker` in [start, end], halving the window while the vendor's
    1000-row cap truncates it. Returns (frames, truncated) or None when budget runs out.
    truncated is True if any window for this ticker stopped at the 31-day boundary."""
    if not budget.spend(COST["insider"]):
        return None
    df = adapter.fetch_insider(start, end, ticker=ticker, limit=INSIDER_LIMIT)
    if len(df) < INSIDER_LIMIT:
        return [df], False
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    if (b - a).days <= 31:
        log.warning("insider %s %s..%s still truncated at %d rows", ticker, start, end, len(df))
        return [df], True
    mid = (a + (b - a) / 2).date()
    left = _insider_window(adapter, budget, ticker, start, mid.isoformat())
    if left is None:
        return None
    left_frames, left_truncated = left
    right = _insider_window(adapter, budget, ticker,
                            (mid + pd.Timedelta(days=1)).isoformat(), end)
    if right is None:
        return None
    right_frames, right_truncated = right
    return left_frames + right_frames, left_truncated or right_truncated


def _flush(es, name: str, frames: list, done: list) -> None:
    if frames:
        es.upsert(name, pd.concat(frames, ignore_index=True))
    if done:
        es.mark_covered(name, done)
    frames.clear()
    done.clear()


def backfill_insider(es, adapter, budget, tickers, start: str, end: str,
                     batch: int = 100) -> bool:
    covered = es.covered("insider")
    todo = [t for t in tickers if t not in covered]
    frames, done, truncated = [], [], []
    try:
        for i, t in enumerate(todo, start=1):
            got = _insider_window(adapter, budget, t, start, end)
            if got is None:
                _flush(es, "insider", frames, done)
                if truncated:
                    es.mark_covered("insider_truncated", truncated)
                log.info("insider: budget reached after %d of %d tickers", i - 1, len(todo))
                return False
            frames_data, is_truncated = got
            frames.extend(frames_data)
            done.append(t)
            if is_truncated:
                truncated.append(t)
            if len(done) >= batch:
                _flush(es, "insider", frames, done)
                if truncated:
                    es.mark_covered("insider_truncated", truncated)
                    truncated.clear()
                log.info("insider: %d/%d tickers", i, len(todo))
    finally:
        _flush(es, "insider", frames, done)
        if truncated:
            es.mark_covered("insider_truncated", truncated)
    return True


def backfill_sentiment(es, adapter, budget, tickers, start: str, end: str,
                       per_call: int = 10, batch: int = 100) -> bool:
    covered = es.covered("sentiment")
    todo = [t for t in tickers if t not in covered]
    frames, done = [], []
    try:
        for i in range(0, len(todo), per_call):
            group = todo[i:i + per_call]
            if not budget.spend(COST["sentiment"] * len(group)):
                _flush(es, "sentiment", frames, done)
                log.info("sentiment: budget reached after %d of %d tickers", i, len(todo))
                return False
            frames.append(adapter.fetch_sentiment(group, start, end))
            done.extend(group)
            if len(done) >= batch:
                _flush(es, "sentiment", frames, done)
                log.info("sentiment: %d/%d tickers", i + len(group), len(todo))
    finally:
        _flush(es, "sentiment", frames, done)
    return True


def run(data_dir: str, adapter, end: str, reserve: int = 20000,
        only=("earnings", "insider", "sentiment"),
        min_market_cap: float = 0.0) -> dict[str, bool]:
    es = EventStore(data_dir)
    budget = Budget(adapter, reserve)
    status: dict[str, bool] = {}
    if "earnings" in only:
        status["earnings"] = backfill_earnings(es, adapter, budget, EARNINGS_FROM, end)
    if "insider" in only:
        tickers = target_tickers(BarStore(data_dir), TICKERS_SINCE, min_market_cap)
        status["insider"] = backfill_insider(es, adapter, budget, tickers, INSIDER_FROM, end)
    if "sentiment" in only:
        store = BarStore(data_dir)
        tickers = target_tickers(store, SENTIMENT_FROM, min_market_cap)
        status["sentiment"] = backfill_sentiment(es, adapter, budget, tickers,
                                                 SENTIMENT_FROM, end)
    for name, complete in status.items():
        if complete:                 # the lab scores a family only once this is set
            es.mark_complete(name)
    return status


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    args = sys.argv[1:]
    reserve = int(args[args.index("--reserve") + 1]) if "--reserve" in args else 20000
    only = tuple(args[args.index("--only") + 1].split(",")) if "--only" in args \
        else ("earnings", "insider", "sentiment")
    min_cap = float(args[args.index("--min-market-cap") + 1]) \
        if "--min-market-cap" in args else 0.0
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    end = datetime.now(timezone.utc).date().isoformat()
    status = run(data_dir, EODHDAdapter(api_token=token), end, reserve=reserve, only=only,
                 min_market_cap=min_cap)
    for name, complete in status.items():
        log.info("%s: %s", name, "complete" if complete
                 else "incomplete — budget reached; run again tomorrow")
    return 0 if all(status.values()) else 3     # 3: resumable, not yet complete


if __name__ == "__main__":
    sys.exit(main())
