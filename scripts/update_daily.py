"""Incremental daily updater — bring the store current cheaply (Step 3).

For each ticker, fetch only bars newer than its last stored date and append them;
refresh corporate actions for updated tickers (for correct adjustment); update the
benchmark; then validate just the new slice and mark the store usable.

Does NOT refresh fundamentals (EODHD's 10-calls-each endpoint) — those are kept from
the periodic fundamentals ingest. So a daily run costs ~1-3 calls per updated ticker.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_daily.py [end_date]
"""
from __future__ import annotations

import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd

from barstore.adapters.eodhd import EODHDAdapter
from barstore.config import load_config
from barstore.store.barstore import BarStore
from barstore.store import schema
from barstore.validate.validator import QualityValidator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("update_daily")


def _next_date(d: str) -> str:
    return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


def update_to_current(store, adapter, end: str, *, vendor: str, benchmark: str = "SPY",
                      ingested_at: str | None = None, per_call_sleep: float = 0.0,
                      refresh_actions: bool = True, on_progress=None) -> int:
    """Append bars newer than each ticker's last stored date up to `end`.
    Returns the number of tickers that got new bars. Leaves the store validated."""
    ingested_at = ingested_at or f"{end}T00:00:00"
    bars = store._read_table("bars")
    if bars.empty:
        raise RuntimeError("store is empty — run the full backfill first")

    last_by = bars.groupby("ticker")["date"].max().to_dict()
    tickers = sorted(last_by)
    new_bars, new_actions = [], []
    updated, n = 0, len(tickers)

    for i, t in enumerate(tickers, start=1):
        start = _next_date(last_by[t])
        if start <= end:
            try:
                eod = adapter.fetch_eod(t, start, end)
            except Exception as e:                   # noqa: BLE001 — isolate one bad ticker
                log.warning("update %s failed: %s", t, e)
                eod = None
            if per_call_sleep:
                time.sleep(per_call_sleep)
            if eod is not None and not eod.empty:
                new_bars.append(eod.assign(ticker=t, source=vendor, ingested_at=ingested_at))
                updated += 1
                if refresh_actions:
                    try:
                        ca = adapter.fetch_corporate_actions(t)
                        if ca is not None and not ca.empty:
                            new_actions.append(ca.assign(ticker=t))
                    except Exception as e:           # noqa: BLE001
                        log.warning("corp actions %s failed: %s", t, e)
                    if per_call_sleep:
                        time.sleep(per_call_sleep)
        if on_progress and (i % 200 == 0 or i == n):
            on_progress(i, n, updated)

    # benchmark
    b = store._read_table("benchmark")
    if not b.empty:
        b_start = _next_date(b["date"].max())
        if b_start <= end:
            try:
                nb = adapter.fetch_eod(benchmark, b_start, end)
                if nb is not None and not nb.empty:
                    b = pd.concat([b, nb[schema.BENCHMARK_COLUMNS]], ignore_index=True) \
                        .drop_duplicates("date", keep="last")
                    store.write_benchmark(b)
            except Exception as e:                   # noqa: BLE001
                log.warning("benchmark update failed: %s", e)

    if not new_bars:
        return 0

    fresh = pd.concat(new_bars, ignore_index=True)
    merged = pd.concat([bars, fresh], ignore_index=True) \
        .drop_duplicates(["ticker", "date"], keep="last")
    store.write_bars(merged)

    actions_df = store._read_table("corporate_actions")
    if new_actions:
        actions_df = pd.concat([actions_df] + new_actions, ignore_index=True) \
            .drop_duplicates(["ticker", "ex_date", "type"], keep="last")
        store.write_corporate_actions(actions_df)

    # validate just the newly-appended slice (fast) then re-mark usable
    meta = store.store_meta()
    store.set_meta(universe_asof=end,
                   history_range=f"{merged['date'].min()}..{end}",
                   vendor=meta.get("vendor", vendor),
                   benchmark_symbol=meta.get("benchmark_symbol", benchmark))
    report = QualityValidator(max_daily_return=0.5).validate(fresh, actions_df)
    if report.quarantined:
        log.warning("new-slice quarantined %d ticker(s): %s",
                    len(report.quarantined), dict(list(report.quarantined.items())[:3]))
    store.mark_validated(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
    return updated


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    cfg = load_config(os.path.join(ROOT, "config.yaml"))
    end = sys.argv[1] if len(sys.argv) > 1 else datetime.now(timezone.utc).date().isoformat()
    store = BarStore(data_dir)
    log.info("updating %s up to %s", data_dir, end)

    def prog(i, n, u):
        log.info("update %d/%d (%d new)", i, n, u)

    updated = update_to_current(store, EODHDAdapter(api_token=token), end,
                                vendor=cfg.vendor, per_call_sleep=0.02, on_progress=prog)
    log.info("DONE. %d tickers updated to %s", updated, end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
