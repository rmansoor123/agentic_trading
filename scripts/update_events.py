"""Nightly refresh of the signal-lab event tables (Phase 2).

  * earnings: the trailing 21 days of the calendar (1 call) — late reports and revised
    actuals replace earlier rows.
  * insider: market-wide filings per weekday over the trailing 14 days, by transaction
    date (10 calls each, ~100 a night). Form 4s are filed up to two business days after
    the trade, sometimes later, so recent days are re-read until they settle. The vendor
    caps a response at 1000 rows; a capped day is logged as truncated.
  * sentiment: the trailing 10 days for covered tickers in today's universe, capped at
    EVENTS_SENTIMENT_MAX_CALLS (default 15000; 5 calls per ticker).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_events.py [END_DATE]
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
log = logging.getLogger("update_events")
INSIDER_LIMIT = 1000
SENTIMENT_COST = 5


def _back(end: str, days: int) -> str:
    return (pd.Timestamp(end) - pd.Timedelta(days=days)).date().isoformat()


def update_earnings(es, adapter, end: str, days: int = 21) -> int:
    return es.upsert("earnings", adapter.fetch_earnings_calendar(_back(end, days), end))


def update_insider(es, adapter, end: str, days: int = 14) -> int:
    frames = []
    for day in pd.bdate_range(_back(end, days), end).strftime("%Y-%m-%d"):
        try:
            df = adapter.fetch_insider(day, day, limit=INSIDER_LIMIT)
            if len(df) >= INSIDER_LIMIT:
                log.warning("insider %s truncated at %d rows (vendor cap)", day, len(df))
            frames.append(df)
        except Exception as e:                    # noqa: BLE001
            log.warning("insider %s fetch failed: %s", day, e)
    if not frames:
        return 0
    return es.upsert("insider", pd.concat(frames, ignore_index=True))


def update_sentiment(es, adapter, tickers, end: str, days: int = 10,
                     max_calls: int = 15000, per_call: int = 10) -> int:
    tickers = list(tickers)

    # Read stored sentiment table and find latest date per ticker
    stored = es.read("sentiment")
    if not stored.empty:
        latest_per_ticker = stored.groupby("ticker")["date"].max()
    else:
        latest_per_ticker = pd.Series(dtype="object")

    # Sort tickers: stalest first (tickers with no data first, then by latest date)
    def sort_key(t):
        if t not in latest_per_ticker.index:
            return (pd.Timestamp.min, t)
        return (pd.Timestamp(latest_per_ticker[t]), t)

    tickers = sorted(tickers, key=sort_key)

    # Apply cap
    capped_tickers = tickers[:max_calls // SENTIMENT_COST]
    if len(capped_tickers) < len(tickers):
        log.info("sentiment cap: refreshing %d of %d tickers", len(capped_tickers), len(tickers))

    # Fetch in batches with per-batch error handling
    frames = []
    for i in range(0, len(capped_tickers), per_call):
        batch = capped_tickers[i:i + per_call]
        try:
            df = adapter.fetch_sentiment(batch, _back(end, days), end)
            frames.append(df)
        except Exception as e:                    # noqa: BLE001
            log.warning("sentiment batch %d fetch failed: %s", i // per_call, e)

    if not frames:
        return 0
    return es.upsert("sentiment", pd.concat(frames, ignore_index=True))


def run(data_dir: str, adapter, end: str) -> dict[str, int]:
    es = EventStore(data_dir)
    out: dict[str, int] = {}
    for name, fn in (("earnings", lambda: update_earnings(es, adapter, end)),
                     ("insider", lambda: update_insider(es, adapter, end))):
        try:
            out[name] = fn()
        except Exception as e:                    # noqa: BLE001 — one table, keep going
            log.warning("%s refresh failed: %s", name, e)
    try:
        store = BarStore(data_dir)
        as_of = store.store_meta()["history_range"].split("..")[1]
        live = set(store.universe(as_of, min_price=5.0, min_dollar_volume=1_000_000.0))
        tickers = sorted(es.covered("sentiment") & live)
        cap = int(os.environ.get("EVENTS_SENTIMENT_MAX_CALLS", "15000"))
        out["sentiment"] = update_sentiment(es, adapter, tickers, end, max_calls=cap)
    except Exception as e:                        # noqa: BLE001
        log.warning("sentiment refresh failed: %s", e)
    return out


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    end = sys.argv[1] if len(sys.argv) > 1 else datetime.now(timezone.utc).date().isoformat()
    out = run(data_dir, EODHDAdapter(api_token=token), end)
    log.info("DONE. new rows: %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
