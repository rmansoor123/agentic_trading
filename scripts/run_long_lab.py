# scripts/run_long_lab.py
"""Pre-registered long-side candidates (docs/superpowers/specs/2026-12-21-long-side-signals-design.md)
on the signal lab's panel, scoring and pass bar.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_long_lab.py [--universe all|large] [--limit N]

Writes <lab dir>/runs/<date>_long.md and .parquet; the lab's results.parquet and status
log are not touched. No API calls.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.book.inputs import attach                          # noqa: E402
from barstore.lab import long_signals as LS                      # noqa: E402
from barstore.lab.evaluate import evaluate_all                   # noqa: E402
from barstore.lab.event_signals import load_event_tables, sessions_of  # noqa: E402
from barstore.lab.leader_signals import load_leader_context      # noqa: E402
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel,  # noqa: E402
                                load_adjusted_bars, load_benchmark)
from barstore.lab.registry import ALL_HORIZONS                   # noqa: E402
from barstore.lab.report import render_summary                   # noqa: E402
from barstore.lab.universes import share_counts, universe        # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(data_dir: str, universe_name: str = "all", years: float = 13.0,
        limit: int | None = None, progress=print) -> pd.DataFrame:
    t0 = time.time()
    uni = universe(universe_name)
    store = BarStore(data_dir)
    allbars = store._read_table("bars")
    cov = sessions.session_coverage(allbars)
    del allbars
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end = days[-1]
    n_eval = int(years * 252)
    eval_start = days[max(0, len(days) - n_eval)]
    load_start = days[max(0, len(days) - n_eval - 300)]
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    if limit:
        tickers = tickers[:limit]
    progress(f"{uni.label}: loading {len(tickers)} tickers {load_start}..{end}")
    bars = load_adjusted_bars(store, tickers, load_start, end, sessions=set(days))
    bench = load_benchmark(store, load_start, end, sessions=set(days))
    events = load_event_tables(data_dir)
    if events is None:
        raise SystemExit("no event tables — run scripts/backfill_events.py")
    shares = share_counts(secs) if uni.min_market_cap > 0 else None
    panel = build_lab_panel(bars, bench, list(LS.INPUT_COLUMNS), keep_from=eval_start,
                            events=events, min_market_cap=uni.min_market_cap, shares=shares,
                            leaders=load_leader_context(data_dir, secs))
    panel = attach(panel, bars, secs, data_dir)
    del bars
    si_path = os.path.join(data_dir, "flow", "short_interest.parquet")
    si = pd.read_parquet(si_path) if os.path.exists(si_path) else None
    earn = events.earnings[events.earnings["ticker"].isin(set(panel["ticker"]))]
    panel = LS.add_long_signals(panel, earn, si, sessions_of(bench))
    progress(f"panel {len(panel):,} rows, {panel['date'].nunique()} dates "
             f"({time.time() - t0:.0f}s); coverage: " + ", ".join(
                 f"{c} {panel[c].notna().mean():.0%}" for c in LS.LONG_COLUMNS))
    res = evaluate_all(panel, LS.registry(), spy_fwd=benchmark_forward_returns(bench, ALL_HORIZONS),
                       progress=lambda i, n, name: progress(f"  [{i}/{n}] {name}"))
    out = os.path.join(data_dir, uni.lab_subdir, "runs")
    os.makedirs(out, exist_ok=True)
    res.to_parquet(os.path.join(out, f"{end}_long.parquet"), index=False)
    md = render_summary(res, end, {"tests": len(res), "dates": int(panel["date"].nunique()),
                                   "years": years, "tickers": int(panel["ticker"].nunique()),
                                   "universe": uni.label + " — long-side candidates (pre-registered 2026-12-21)"})
    with open(os.path.join(out, f"{end}_long.md"), "w") as f:
        f.write(md)
    progress(f"done in {time.time() - t0:.0f}s — {int(res['passed'].sum())} of {len(res)} pass")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", default="all")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), a.universe, limit=a.limit,
        progress=lambda m: print(m, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
