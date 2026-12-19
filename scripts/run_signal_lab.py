# scripts/run_signal_lab.py
"""Signal lab — score every signal for every bucket (2-7) and side, on adjusted history.

Weekly (run_weekly.sh). Writes data/lab/results.parquet, data/lab/runs/<date>.parquet,
data/lab/runs/<date>.md and appends status changes to data/lab/status_log.parquet.
No API calls; reads the event tables when they exist. Default 13 years of evaluation
history: bucket 7 (252-day horizon) needs ~11.2 years to clear the history guard (see barstore.lab.verdict).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_signal_lab.py [--years 13] [--limit N]
        [--universe all|large]

`--universe large` scores the same signals on stocks worth $2B+ that day (see
barstore.lab.universes) and writes to data/lab_large/ instead of data/lab/.
"""
from __future__ import annotations

import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                    # noqa: E402
from barstore.events.tables import EventStore                   # noqa: E402
from barstore.lab.catalog import TABLE_FAMILY, default_registry, full_registry  # noqa: E402
from barstore.lab.event_signals import load_event_tables  # noqa: E402
from barstore.lab.evaluate import evaluate_all                  # noqa: E402
from barstore.lab.leader_signals import load_leader_context     # noqa: E402
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel,  # noqa: E402
                                load_adjusted_bars, load_benchmark)
from barstore.lab.registry import ALL_HORIZONS                  # noqa: E402
from barstore.lab.universes import share_counts, universe       # noqa: E402
from barstore.lab.report import (append_status_log, render_summary,  # noqa: E402
                                 save_run, status_changes)
from barstore.store.barstore import BarStore                    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOOKBACK_SESSIONS = 300        # warm-up for 252-day rolling metrics


def run(data_dir: str, years: float = 13.0, limit: int | None = None,
        min_price: float = 5.0, min_dollar_volume: float = 1e6,
        out_dir: str | None = None, progress=print, universe_name: str = "all") -> dict:
    t0 = time.time()
    uni = universe(universe_name)
    store = BarStore(data_dir)
    lab_dir = out_dir or os.path.join(data_dir, uni.lab_subdir)
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    del bars_all
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end = days[-1]
    n_eval = int(years * 252)
    eval_start = days[max(0, len(days) - n_eval)]
    load_start = days[max(0, len(days) - n_eval - _LOOKBACK_SESSIONS)]

    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    if limit:
        tickers = tickers[:limit]
    progress(f"loading adjusted bars for {len(tickers)} tickers {load_start}..{end}")
    bars = load_adjusted_bars(store, tickers, load_start, end, sessions=set(days))
    bench = load_benchmark(store, load_start, end, sessions=set(days))

    events = load_event_tables(data_dir)
    if events is not None:
        # score a family only once its backfill finished: a half-covered table would
        # rank the covered names against an arbitrary subset of the market
        complete = EventStore(data_dir).complete()
        families = {TABLE_FAMILY[t] for t in TABLE_FAMILY if t in complete}
        skipped = sorted(set(TABLE_FAMILY.values()) - families)
        if skipped:
            progress(f"event families skipped (backfill incomplete): {', '.join(skipped)}")
        if not families:
            events = None
    if events is None:
        reg = default_registry()
        progress("no event tables — price signals only (run scripts/backfill_events.py)")
    else:
        reg = full_registry(families=families)
        progress(f"event families scored: {', '.join(sorted(families))}")
        progress(f"event tables: {len(events.earnings):,} earnings, "
                 f"{len(events.insider):,} insider ({len(events.insider_covered):,} tickers), "
                 f"{len(events.sentiment):,} sentiment ({len(events.sentiment_covered):,} tickers)")
    shares = share_counts(secs) if uni.min_market_cap > 0 else None
    leaders = load_leader_context(data_dir, secs)
    if leaders.industry_ret63 is None:
        progress("no data/macro/industries.parquet — rs_vs_industry_63 has no values "
                 "(run scripts/update_macro.py market --full)")
    progress(f"building panel ({len(bars):,} bars, universe {uni.label})")
    panel = build_lab_panel(bars, bench, reg.columns(), min_price=min_price,
                            min_dollar_volume=min_dollar_volume, keep_from=eval_start,
                            events=events, min_market_cap=uni.min_market_cap,
                            shares=shares, leaders=leaders)
    del bars                              # cut peak memory before evaluation
    progress(f"panel: {len(panel):,} ticker-days, {panel['date'].nunique():,} dates "
             f"({time.time() - t0:.0f}s)")

    spy_fwd = benchmark_forward_returns(bench, ALL_HORIZONS)
    results = evaluate_all(panel, reg, spy_fwd=spy_fwd,
                           progress=lambda i, n, name: progress(f"  [{i}/{n}] {name}"))
    prev_path = os.path.join(lab_dir, "results.parquet")
    prev = pd.read_parquet(prev_path) if os.path.exists(prev_path) else None
    run_date = end
    save_run(results, lab_dir, run_date)
    changes = append_status_log(status_changes(prev, results, run_date), lab_dir)
    summary = render_summary(results, run_date, {
        "tests": len(results), "dates": int(panel["date"].nunique()), "years": years,
        "tickers": int(panel["ticker"].nunique()), "universe": uni.label})
    summary_path = os.path.join(lab_dir, "runs", f"{run_date}.md")
    with open(summary_path, "w") as f:
        f.write(summary)
    progress(f"done in {time.time() - t0:.0f}s — {int(results['passed'].sum())} passed, "
             f"{changes} status change(s); summary {summary_path}")
    return {"results": results, "summary": summary, "summary_path": summary_path,
            "changes": changes}


def main() -> int:
    args = sys.argv[1:]
    years = float(args[args.index("--years") + 1]) if "--years" in args else 13.0
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    name = args[args.index("--universe") + 1] if "--universe" in args else "all"
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    out = run(data_dir, years=years, limit=limit, universe_name=name)
    print()
    print(out["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
