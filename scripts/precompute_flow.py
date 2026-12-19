"""Nightly buying/selling-pressure metrics for every stock in the tradeable universe.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_flow.py [--keep 20]

Writes data/flow/daily_pressure.parquet: the last `keep` sessions of every metric in
barstore.flow.pressure (accumulation/distribution, up/down volume, close location, money
flow, OBV slope, short-volume ratios, short interest) for universe rows, with `large`
marking the $2B+ names. Computed from ~150 sessions of bars (the longest window is 60
plus the 50-session volume average), the FINRA tables and the securities' share counts.
The full-history evaluation is scripts/run_flow_eval.py. No API calls. Runs from the 6 AM
job after ingest_finra.py update; research data — a failure never fails the morning run.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                    # noqa: E402
from barstore.flow import finra, panel as FP                     # noqa: E402
from barstore.lab.panel import load_adjusted_bars                 # noqa: E402
from barstore.lab.universes import share_counts                  # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("precompute_flow")
LOOKBACK = 150


def run(data_dir: str, keep: int = 20) -> str:
    t0 = time.time()
    store = BarStore(data_dir)
    allbars = store._read_table("bars")
    cov = sessions.session_coverage(allbars)
    del allbars
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end, start = days[-1], days[max(0, len(days) - LOOKBACK - keep)]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    bars = load_adjusted_bars(store, tickers, start, end, sessions=set(days))
    sv = FP.load_short_volume(finra.ShortVolumeStore(data_dir), tickers, start=start)
    si = FP.load_short_interest(finra.ShortInterestStore(data_dir).load(), tickers)
    keep_from = days[max(0, len(days) - keep)]
    out = FP.build(bars, sv, si, share_counts(secs), keep_from=keep_from)
    path = os.path.join(data_dir, "flow", "daily_pressure.parquet")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    out.to_parquet(tmp, index=False)
    os.replace(tmp, path)
    log.info("daily pressure %s..%s: %d rows, %d tickers (%.0fs) -> %s", keep_from, end,
             len(out), out["ticker"].nunique() if len(out) else 0, time.time() - t0, path)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--keep", type=int, default=20)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), a.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
