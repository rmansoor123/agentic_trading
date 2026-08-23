"""Resilient full-universe EODHD ingest.

Hardened against the failure that once left the store empty: the loop now
**checkpoints partial progress to disk**, the benchmark fetch is **guarded**
(a failure degrades to no-benchmark instead of crashing), and the store is
**validated + marked usable** at the end. Core logic is factored into pure
functions (`run_ingest`, `safe_fetch_benchmark`, `persist_store`) so it is unit
tested (see tests/test_ingest_full.py); importing this module has no side effects.

Run:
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
from barstore.store import schema
from barstore.validate.validator import QualityValidator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS_PATH = os.path.join(ROOT, "scripts", "ingest_status.json")
LOG_PATH = os.path.join(ROOT, "scripts", "ingest.log")

NASDAQ_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
BENCHMARK = "SPY"
PER_CALL_SLEEP_S = 0.02          # ~50 req/s budget (paid tier allows 1000/min)
CHECKPOINT_EVERY = 500           # flush partial progress to disk every N tickers

log = logging.getLogger("ingest_full")   # configured in main(), not at import


def write_status(state: dict) -> None:
    with open(STATUS_PATH, "w") as f:
        json.dump(state, f, indent=2)


# --------------------------------------------------------------------------
# Pure, testable core
# --------------------------------------------------------------------------
def fetch_ticker(adapter, rowdict, start, end, vendor, ingested_at, *,
                 fetch_fundamentals=False, sleep_s=PER_CALL_SLEEP_S):
    """Fetch one ticker. Returns (eod_df|None, ca_df|None, security|None, reason|None).

    Fundamentals are OFF by default (not in the EOD+Intraday plan — calling it would
    be one wasted 403 per ticker). Name/exchange/type then come from the universe row.
    """
    ticker = rowdict["ticker"]
    eod = adapter.fetch_eod(ticker, start, end)
    if sleep_s:
        time.sleep(sleep_s)
    if eod is None or eod.empty:
        return None, None, None, "empty_eod"
    eod = eod.assign(ticker=ticker, source=vendor, ingested_at=ingested_at)

    ca = adapter.fetch_corporate_actions(ticker)
    if sleep_s:
        time.sleep(sleep_s)
    ca = ca.assign(ticker=ticker) if (ca is not None and not ca.empty) else None

    meta = {}
    if fetch_fundamentals:
        meta = adapter.fetch_metadata(ticker) or {}
        if sleep_s:
            time.sleep(sleep_s)

    security = {
        "ticker": ticker,
        "name": (meta.get("name") or rowdict.get("name", "")),
        "exchange": (meta.get("exchange") or rowdict.get("exchange", "")),
        "type": (meta.get("type") or rowdict.get("type", "")),
        "sector": meta.get("sector", ""),
        "industry": meta.get("industry", ""),
        "first_date": eod["date"].min(),
        "last_date": eod["date"].max(),
        "is_active": True,
        "market_cap": float(meta.get("market_cap", 0.0) or 0.0),
        "shares_outstanding": float(meta.get("shares_outstanding", 0.0) or 0.0),
    }
    for k in ("pe", "peg", "pb", "ps", "ev_ebitda", "profit_margin", "roe",
              "dividend_yield", "eps", "eps_est_next_year", "analyst_target"):
        security[k] = float(meta.get(k, 0.0) or 0.0)
    return eod, ca, security, None


def run_ingest(adapter, universe, store, start, end, vendor, *, ingested_at,
               checkpoint_every=CHECKPOINT_EVERY, fetch_fundamentals=False,
               per_call_sleep=PER_CALL_SLEEP_S, on_progress=None,
               seed_bars=None, seed_actions=None, seed_secs=None):
    """Loop the universe with per-ticker isolation and periodic disk checkpoints.

    Returns (all_bars, all_actions, securities, failures). A checkpoint flushes
    whatever has been collected so far so a crash never discards prior progress.
    seed_* preload already-ingested data (resume) so checkpoints write the union,
    never overwriting prior progress with only the new tickers.
    """
    all_bars = list(seed_bars or [])
    all_actions = list(seed_actions or [])
    securities = list(seed_secs or [])
    failures = []
    n = len(universe)
    for i, row in enumerate(universe.itertuples(index=False), start=1):
        rowdict = row._asdict()
        ticker = rowdict["ticker"]
        try:
            eod, ca, sec, reason = fetch_ticker(
                adapter, rowdict, start, end, vendor, ingested_at,
                fetch_fundamentals=fetch_fundamentals, sleep_s=per_call_sleep)
            if reason:
                failures.append({"ticker": ticker, "reason": reason})
            else:
                all_bars.append(eod)
                if ca is not None:
                    all_actions.append(ca)
                securities.append(sec)
        except Exception as e:                       # noqa: BLE001 — isolate one bad ticker
            failures.append({"ticker": ticker, "reason": str(e)[:200]})

        if on_progress and (i % 100 == 0 or i == n):
            on_progress(i, n, len(securities), len(failures))

        if checkpoint_every and i % checkpoint_every == 0 and securities:
            try:
                persist_store(store, all_bars, all_actions, securities, None,
                              end=end, vendor=vendor, validate=False)
                log.info("checkpoint: flushed %d ok / %d processed to disk", len(securities), i)
            except Exception as e:                   # noqa: BLE001 — a checkpoint must never kill the run
                log.warning("checkpoint at %d failed (continuing): %s", i, e)

    return all_bars, all_actions, securities, failures


def safe_fetch_benchmark(adapter, start, end, *, benchmark=BENCHMARK, retries=3, sleep_s=1.0):
    """Fetch the benchmark, retrying and then degrading to empty on persistent failure.

    This is the fix for the original crash: the benchmark fetch can NEVER abort the
    run and discard everything already collected.
    """
    for attempt in range(1, retries + 1):
        try:
            bench = adapter.fetch_eod(benchmark, start, end)
            bench_ca = adapter.fetch_corporate_actions(benchmark)
            return (bench if bench is not None else _empty(schema.BENCHMARK_COLUMNS),
                    bench_ca if bench_ca is not None else _empty(schema.CORPORATE_ACTIONS_COLUMNS))
        except Exception as e:                       # noqa: BLE001
            log.warning("benchmark fetch attempt %d/%d failed: %s", attempt, retries, e)
            if sleep_s:
                time.sleep(sleep_s)
    log.error("benchmark unavailable after %d attempts — proceeding WITHOUT benchmark", retries)
    return _empty(schema.BENCHMARK_COLUMNS), _empty(schema.CORPORATE_ACTIONS_COLUMNS)


def _empty(cols) -> pd.DataFrame:
    return pd.DataFrame(columns=cols)


def persist_store(store, all_bars, all_actions, securities, bench, *,
                  end, vendor, benchmark=BENCHMARK, validate=True):
    """Write everything collected so far to the store. Always writes (never partial-
    crashes on empty inputs); optionally runs the quality gate and marks the store
    usable. Returns the ValidationReport when validate=True, else None.
    """
    bars = (pd.concat(all_bars, ignore_index=True) if all_bars
            else _empty(schema.BARS_COLUMNS))
    actions = (pd.concat(all_actions, ignore_index=True) if all_actions
               else _empty(schema.CORPORATE_ACTIONS_COLUMNS))

    store.write_bars(bars)
    store.write_corporate_actions(actions)
    store.write_securities(pd.DataFrame(securities, columns=schema.SECURITIES_COLUMNS))
    store.write_delistings(_empty(schema.DELISTINGS_COLUMNS))
    store.write_benchmark(bench if (bench is not None and not bench.empty)
                          else _empty(schema.BENCHMARK_COLUMNS))

    hist_range = f"{bars['date'].min()}..{bars['date'].max()}" if not bars.empty else ""
    store.set_meta(universe_asof=end, history_range=hist_range,
                   vendor=vendor, benchmark_symbol=benchmark)

    if validate and not bars.empty:
        report = QualityValidator(max_daily_return=0.5).validate(bars, actions)
        if report.quarantined:
            log.warning("quality gate quarantined %d ticker(s), e.g. %s",
                        len(report.quarantined), dict(list(report.quarantined.items())[:3]))
        if report.passed:
            store.mark_validated(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
            log.info("store validated and marked usable")
        else:
            log.error("quality gate FAILED (fatal) — store written but NOT marked usable")
        return report
    return None


# --------------------------------------------------------------------------
# Entry point (all I/O and side effects live here)
# --------------------------------------------------------------------------
def main() -> int:
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(message)s",
        level=logging.INFO,
        handlers=[logging.FileHandler(LOG_PATH, mode="w"), logging.StreamHandler()],
    )
    started_at = datetime.now(timezone.utc)
    cfg = load_config(os.path.join(ROOT, "config.yaml"))
    token = os.environ.get("EODHD_API_TOKEN", "") or cfg.api_token
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2

    end = started_at.date().isoformat()
    start = f"{started_at.year - cfg.history_years}-{started_at.strftime('%m-%d')}"
    log.info("date range: %s .. %s (%d years requested; each ticker returns from inception)",
             start, end, cfg.history_years)

    log.info("downloading universe files")
    nd = requests.get(NASDAQ_URL, timeout=60).text
    ot = requests.get(OTHER_URL, timeout=60).text
    universe = build_universe(nd, ot)
    log.info("universe size: %d tickers", len(universe))

    data_dir = os.environ.get("BARSTORE_DATA_DIR") or cfg.data_dir
    log.info("target store: %s", data_dir)
    store = BarStore(data_dir)
    ingested_at = started_at.strftime("%Y-%m-%dT%H:%M:%S")

    # Resume: skip tickers already in the target store and seed their data so the
    # final/checkpoint writes emit the union (INGEST_RESUME=1). Safe to re-run after
    # a network drop — it only fetches what's missing.
    seed_bars, seed_actions, seed_secs, done = [], [], [], set()
    if os.environ.get("INGEST_RESUME", "").lower() in ("1", "true", "yes"):
        try:
            prev_secs = store._read_table("securities")
            prev_bars = store._read_table("bars")
            prev_actions = store._read_table("corporate_actions")
            done = set(prev_secs["ticker"].unique()) if not prev_secs.empty else set()
            seed_bars = [prev_bars] if not prev_bars.empty else []
            seed_actions = ([prev_actions[prev_actions["ticker"] != BENCHMARK]]
                            if not prev_actions.empty else [])
            seed_secs = prev_secs.to_dict("records") if not prev_secs.empty else []
            before = len(universe)
            universe = universe[~universe["ticker"].isin(done)].reset_index(drop=True)
            log.info("RESUME: %d already ingested; %d of %d tickers remaining",
                     len(done), len(universe), before)
        except Exception as e:                       # noqa: BLE001
            log.warning("resume: could not read existing store (%s); starting fresh", e)

    def on_progress(i, n, ok, fail):
        elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
        rate = i / elapsed if elapsed > 0 else 0
        eta_s = (n - i) / rate if rate > 0 else 0
        log.info("progress: %d/%d (%.1f%%) | ok=%d fail=%d | %.1f tk/s | eta %.1f min",
                 i, n, 100.0 * i / n, ok, fail, rate, eta_s / 60)
        write_status({"phase": "ingesting", "universe_size": int(n), "processed": i,
                      "succeeded": ok, "failed": fail, "rate_tickers_per_sec": round(rate, 2),
                      "eta_minutes": round(eta_s / 60, 1), "started_at": started_at.isoformat(),
                      "date_range": f"{start}..{end}"})

    all_bars, all_actions, securities, failures = run_ingest(
        adapter=EODHDAdapter(api_token=token), universe=universe, store=store,
        start=start, end=end, vendor=cfg.vendor, ingested_at=ingested_at,
        on_progress=on_progress,
        seed_bars=seed_bars, seed_actions=seed_actions, seed_secs=seed_secs)

    log.info("loop done (%d ok, %d failed). fetching benchmark %s", len(securities),
             len(failures), BENCHMARK)
    bench, bench_ca = safe_fetch_benchmark(EODHDAdapter(api_token=token), start, end)
    if not bench_ca.empty:
        all_actions.append(bench_ca.assign(ticker=BENCHMARK))

    log.info("final write: bars=%d frames, actions=%d frames, securities=%d",
             len(all_bars), len(all_actions), len(securities))
    report = persist_store(store, all_bars, all_actions, securities, bench,
                           end=end, vendor=cfg.vendor, validate=True)

    finished_at = datetime.now(timezone.utc)
    elapsed_min = (finished_at - started_at).total_seconds() / 60
    bars_rows = int(sum(len(b) for b in all_bars))
    log.info("DONE. elapsed=%.1f min  bars=%d rows  securities=%d  failures=%d",
             elapsed_min, bars_rows, len(securities), len(failures))

    write_status({
        "phase": "complete",
        "universe_size": int(len(universe)),
        "succeeded": len(securities),
        "failed": len(failures),
        "bars_rows": bars_rows,
        "history_range": report is not None and "" or "",
        "validated": bool(report and report.passed),
        "quarantined": len(report.quarantined) if report else 0,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "elapsed_minutes": round(elapsed_min, 1),
        "failures_sample": failures[:30],
        "total_failures": len(failures),
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
