"""Full-universe EODHD ingest, designed to survive partial failures.

- Downloads NASDAQ + other-listed symbol files.
- Loops every ticker with per-ticker try/except.
- Progress every 100 tickers to stdout + ingest.log.
- Writes a status JSON the watcher can poll: scripts/ingest_status.json.
- Final store writes happen at the end (BarStore has no append API in Phase 0).

Run:
    DB_BACKEND=postgres node --env-file=.env scripts/ingest_full.py
    # or simply:
    set -a && source .env && set +a && .venv/bin/python scripts/ingest_full.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter
from barstore.config import load_config
from barstore.ingest.universe import build_universe
from barstore.store.barstore import BarStore

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS_PATH = os.path.join(ROOT, "scripts", "ingest_status.json")
LOG_PATH = os.path.join(ROOT, "scripts", "ingest.log")

NASDAQ_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
BENCHMARK = "SPY"
PER_CALL_SLEEP_S = 0.05  # ~20 req/s budget against EODHD

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(message)s",
    level=logging.INFO,
    handlers=[logging.FileHandler(LOG_PATH, mode="w"), logging.StreamHandler()],
)
log = logging.getLogger("ingest_full")


def write_status(state: dict) -> None:
    with open(STATUS_PATH, "w") as f:
        json.dump(state, f, indent=2)


def main() -> int:
    started_at = datetime.now(timezone.utc)
    cfg = load_config(os.path.join(ROOT, "config.yaml"))
    token = os.environ.get("EODHD_API_TOKEN", "") or cfg.api_token
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2

    end = started_at.date().isoformat()
    start = f"{started_at.year - cfg.history_years}-{started_at.strftime('%m-%d')}"
    log.info("date range: %s .. %s (%d years)", start, end, cfg.history_years)

    log.info("downloading universe files")
    nd = requests.get(NASDAQ_URL, timeout=60).text
    ot = requests.get(OTHER_URL, timeout=60).text
    universe = build_universe(nd, ot)
    log.info("universe size: %d tickers", len(universe))

    write_status({
        "phase": "ingesting",
        "universe_size": int(len(universe)),
        "processed": 0,
        "succeeded": 0,
        "failed": 0,
        "started_at": started_at.isoformat(),
        "date_range": f"{start}..{end}",
    })

    adapter = EODHDAdapter(api_token=token)
    all_bars: list[pd.DataFrame] = []
    all_actions: list[pd.DataFrame] = []
    securities: list[dict] = []
    failures: list[dict] = []
    ingested_at = started_at.strftime("%Y-%m-%dT%H:%M:%S")

    for i, row in enumerate(universe.itertuples(index=False), start=1):
        ticker = row.ticker
        try:
            eod = adapter.fetch_eod(ticker, start, end)
            time.sleep(PER_CALL_SLEEP_S)
            if eod.empty:
                failures.append({"ticker": ticker, "reason": "empty_eod"})
                continue
            eod = eod.assign(ticker=ticker, source=cfg.vendor, ingested_at=ingested_at)
            all_bars.append(eod)

            ca = adapter.fetch_corporate_actions(ticker)
            time.sleep(PER_CALL_SLEEP_S)
            if not ca.empty:
                all_actions.append(ca.assign(ticker=ticker))

            meta = adapter.fetch_metadata(ticker)
            time.sleep(PER_CALL_SLEEP_S)
            securities.append({
                "ticker": ticker,
                "name": meta["name"] or row.name,
                "exchange": meta["exchange"] or row.exchange,
                "type": meta["type"] or row.type,
                "sector": meta["sector"],
                "industry": meta["industry"],
                "first_date": eod["date"].min(),
                "last_date": eod["date"].max(),
                "is_active": True,
            })
        except Exception as e:
            failures.append({"ticker": ticker, "reason": str(e)[:200]})

        if i % 100 == 0 or i == len(universe):
            elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
            rate = i / elapsed if elapsed > 0 else 0
            eta_s = (len(universe) - i) / rate if rate > 0 else 0
            log.info(
                "progress: %d/%d (%.1f%%) | ok=%d fail=%d | %.1f tk/s | eta %.1f min",
                i, len(universe), 100.0 * i / len(universe),
                len(securities), len(failures), rate, eta_s / 60,
            )
            write_status({
                "phase": "ingesting",
                "universe_size": int(len(universe)),
                "processed": i,
                "succeeded": len(securities),
                "failed": len(failures),
                "rate_tickers_per_sec": round(rate, 2),
                "eta_minutes": round(eta_s / 60, 1),
                "started_at": started_at.isoformat(),
                "date_range": f"{start}..{end}",
            })

    log.info("loop done. fetching benchmark %s", BENCHMARK)
    bench = adapter.fetch_eod(BENCHMARK, start, end)
    bench_ca = adapter.fetch_corporate_actions(BENCHMARK)
    if not bench_ca.empty:
        all_actions.append(bench_ca.assign(ticker=BENCHMARK))

    log.info("writing store: bars=%d frames, actions=%d frames, securities=%d",
             len(all_bars), len(all_actions), len(securities))
    bars = pd.concat(all_bars, ignore_index=True) if all_bars else pd.DataFrame()
    actions = (
        pd.concat(all_actions, ignore_index=True) if all_actions
        else pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])
    )

    store = BarStore(cfg.data_dir)
    store.write_bars(bars)
    store.write_corporate_actions(actions)
    store.write_securities(pd.DataFrame(securities))
    store.write_delistings(pd.DataFrame(columns=["ticker", "delist_date", "reason", "final_value"]))
    store.write_benchmark(bench)

    hist_range = f"{bars['date'].min()}..{bars['date'].max()}" if not bars.empty else ""
    store.set_meta(
        universe_asof=end,
        history_range=hist_range,
        vendor=cfg.vendor,
        benchmark_symbol=BENCHMARK,
    )

    finished_at = datetime.now(timezone.utc)
    elapsed_min = (finished_at - started_at).total_seconds() / 60
    log.info("DONE. elapsed=%.1f min  bars=%d rows  actions=%d rows  securities=%d  failures=%d",
             elapsed_min, len(bars), len(actions), len(securities), len(failures))

    write_status({
        "phase": "complete",
        "universe_size": int(len(universe)),
        "succeeded": len(securities),
        "failed": len(failures),
        "bars_rows": int(len(bars)),
        "actions_rows": int(len(actions)),
        "history_range": hist_range,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "elapsed_minutes": round(elapsed_min, 1),
        "failures_sample": failures[:30],
        "total_failures": len(failures),
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
