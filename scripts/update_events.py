"""Nightly refresh of the signal-lab event tables (Phase 2).

  * earnings: the trailing 21 days of the calendar (1 call) — late reports and revised
    actuals replace earlier rows.
  * insider: market-wide filings per weekday over the trailing 35 days, by transaction
    date (10 calls each, ~250 a night). Form 4s are due two business days after the
    trade but are often filed weeks late, so recent days are re-read until they settle.
    The vendor caps a response at 1000 rows; a capped day is logged as truncated.
  * sentiment: covered tickers with a bar in the last 30 days (not only today's liquid
    universe), least recently fetched first, capped at EVENTS_SENTIMENT_MAX_CALLS
    (default 30000 = 6,000 tickers; 5 calls per ticker). Each batch reads from its oldest fetch date
    minus 3 days.

Catch-up: earnings and insider remember the end date of the last run with no failed
request (EventStore.fetched_through) and widen the window back to it after missed
nights; sentiment remembers a fetch date per ticker. A window never reaches back more
than MAX_CATCHUP_DAYS — a longer gap needs scripts/backfill_events.py.

Sentiment stops starting batches after EVENTS_SENTIMENT_MAX_SECONDS (default 1200).
`--no-sentiment` / `--sentiment-only` split the run: the end-of-day job refreshes earnings
and insider before the leads and sentiment last.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_events.py [END_DATE]
        [--no-sentiment | --sentiment-only]
"""
from __future__ import annotations

import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter          # noqa: E402
from barstore.events.tables import EventStore             # noqa: E402
from barstore.store.barstore import BarStore              # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("update_events")
INSIDER_LIMIT = 1000
SENTIMENT_COST = 5
MAX_CATCHUP_DAYS = 120
SENTIMENT_OVERLAP_DAYS = 3
TRADING_LOOKBACK_DAYS = 30


def _back(end: str, days: int) -> str:
    return (pd.Timestamp(end) - pd.Timedelta(days=days)).date().isoformat()


def _start(es, name: str, end: str, days: int) -> str:
    """Window start: `days` before the earlier of `end` and the last complete refresh,
    never before end - MAX_CATCHUP_DAYS."""
    start = _back(end, days)
    done = es.fetched_through(name)
    if done is not None:
        start = min(start, _back(done, days))
        if done < _back(end, MAX_CATCHUP_DAYS):
            log.warning("%s: last complete refresh %s is more than %d days back; "
                        "run backfill_events.py", name, done, MAX_CATCHUP_DAYS)
    return max(start, _back(end, MAX_CATCHUP_DAYS))


def update_earnings(es, adapter, end: str, days: int = 21) -> int:
    n = es.upsert("earnings",
                  adapter.fetch_earnings_calendar(_start(es, "earnings", end, days), end))
    es.set_fetched_through("earnings", end)
    return n


UPCOMING_DAYS = 90
UPCOMING_FILE = "earnings_upcoming.parquet"


def update_upcoming(data_dir: str, adapter, end: str, days: int = UPCOMING_DAYS) -> int:
    """Scheduled reports after `end` (one request), replacing data/earnings_upcoming.parquet
    whole each run so a moved date never leaves a stale copy. Read by the conviction score
    (earnings inside the holding period); the lab never reads it."""
    start = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    stop = (date.fromisoformat(end) + timedelta(days=days)).isoformat()
    df = adapter.fetch_earnings_calendar(start, stop)
    df = df[(df["report_date"] > end) & df["actual"].isna()] if not df.empty else df
    df = df.sort_values(["ticker", "report_date"]).drop_duplicates("ticker").reset_index(drop=True)
    path = os.path.join(data_dir, UPCOMING_FILE)
    df.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)
    return len(df)


def update_insider(es, adapter, end: str, days: int = 35) -> int:
    frames, failed = [], False
    for day in pd.bdate_range(_start(es, "insider", end, days), end).strftime("%Y-%m-%d"):
        try:
            df = adapter.fetch_insider(day, day, limit=INSIDER_LIMIT)
            if len(df) >= INSIDER_LIMIT:
                log.warning("insider %s truncated at %d rows (vendor cap)", day, len(df))
            frames.append(df)
        except Exception as e:                    # noqa: BLE001
            failed = True
            log.warning("insider %s fetch failed: %s", day, e)
    n = es.upsert("insider", pd.concat(frames, ignore_index=True)) if frames else 0
    if not failed:
        es.set_fetched_through("insider", end)
    return n


def update_sentiment(es, adapter, tickers, end: str, max_calls: int = 30000,
                     per_call: int = 10, max_seconds: float | None = None,
                     clock=time.monotonic) -> int:
    """Refresh the least recently fetched tickers first (never fetched since the
    backfill first, then by fetch date, then ticker); each batch reads from its oldest
    fetch date minus SENTIMENT_OVERLAP_DAYS, floored at end - MAX_CATCHUP_DAYS.

    `max_seconds` stops starting new batches once that much time has passed (the vendor's
    sentiment endpoint has timed out for hours); what was fetched is kept, and the
    tickers not reached stay stalest, so the next run takes them first."""
    fetched = es.sentiment_fetched()
    floor = _back(end, MAX_CATCHUP_DAYS)
    order = sorted(tickers, key=lambda t: (t in fetched, fetched.get(t, ""), t))
    capped = order[:max_calls // SENTIMENT_COST]
    if len(capped) < len(order):
        log.info("sentiment cap: refreshing %d of %d tickers", len(capped), len(order))

    frames, done = [], []
    t0 = clock()
    for i in range(0, len(capped), per_call):
        if max_seconds is not None and clock() - t0 >= max_seconds:
            log.info("sentiment time limit (%ss): stopped after %d of %d tickers",
                     max_seconds, len(done), len(capped))
            break
        batch = capped[i:i + per_call]
        known = [fetched[t] for t in batch if t in fetched]
        start = floor if len(known) < len(batch) \
            else max(_back(min(known), SENTIMENT_OVERLAP_DAYS), floor)
        try:
            frames.append(adapter.fetch_sentiment(batch, start, end))
            done.extend(batch)
        except Exception as e:                    # noqa: BLE001
            log.warning("sentiment batch %d fetch failed: %s", i // per_call, e)
    if not frames:
        return 0
    added = es.upsert("sentiment", pd.concat(frames, ignore_index=True))
    es.set_sentiment_fetched(done, end)          # only after the rows are stored
    return added


def trading_tickers(store, end: str, days: int = TRADING_LOOKBACK_DAYS) -> set[str]:
    """Tickers with a bar in the `days` calendar days ending at `end`."""
    bars = store._read_table("bars")[["ticker", "date"]]
    recent = bars[(bars["date"] >= _back(end, days)) & (bars["date"] <= end)]
    return set(recent["ticker"])


def run(data_dir: str, adapter, end: str, earnings_insider: bool = True,
        sentiment: bool = True) -> dict[str, int]:
    """The end-of-day run refreshes earnings and insider before the leads and sentiment
    last (no live signal uses it), so a slow sentiment endpoint never delays the leads."""
    es = EventStore(data_dir)
    out: dict[str, int] = {}
    if earnings_insider:
        for name, fn in (("earnings", lambda: update_earnings(es, adapter, end)),
                         ("insider", lambda: update_insider(es, adapter, end)),
                         ("upcoming", lambda: update_upcoming(data_dir, adapter, end))):
            try:
                out[name] = fn()
            except Exception as e:                # noqa: BLE001 — one table, keep going
                log.warning("%s refresh failed: %s", name, e)
    if sentiment:
        try:
            tickers = sorted(es.covered("sentiment") & trading_tickers(BarStore(data_dir), end))
            cap = int(os.environ.get("EVENTS_SENTIMENT_MAX_CALLS", "30000"))
            limit = float(os.environ.get("EVENTS_SENTIMENT_MAX_SECONDS", "1200"))
            out["sentiment"] = update_sentiment(es, adapter, tickers, end, max_calls=cap,
                                                max_seconds=limit)
        except Exception as e:                    # noqa: BLE001
            log.warning("sentiment refresh failed: %s", e)
    return out


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    end = args[0] if args else datetime.now(timezone.utc).date().isoformat()
    out = run(data_dir, EODHDAdapter(api_token=token), end,
              earnings_insider="--sentiment-only" not in sys.argv,
              sentiment="--no-sentiment" not in sys.argv)
    log.info("DONE. new rows: %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
