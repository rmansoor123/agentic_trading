# scripts/run_increment_test.py
"""Pre-registered: does the short side of tight_after_beats add to the live shorts?
(docs/superpowers/specs/2026-12-24-short-increment-test-design.md)

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_increment_test.py [--universe all|large] [--limit N] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import increment as I                          # noqa: E402
from barstore.lab.catalog import full_registry                   # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.long_signals import _rank                      # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars, load_benchmark  # noqa: E402
from barstore.lab.registry import BUCKET_HORIZONS, Signal        # noqa: E402
from barstore.lab.universes import share_counts, universe        # noqa: E402
from barstore.lab.verdict import PassBar, judge                  # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CANDIDATE = Signal("tight_after_beats", "combo", 1, "tight_beats", "wide bands after misses (short side)")
CELLS = {
    ("all", 2): ["reversal_1d", "reversal_3d", "reversal_5d", "reversal_10d", "mfi_reversal",
                 "max_daily_return", "return_skew", "earnings_surprise", "beat_streak"],
    ("all", 4): ["reversal_1d", "reversal_3d", "reversal_5d", "mfi_reversal"],
    ("large", 4): ["reversal_3d", "earnings_surprise", "beat_streak"],
}
MAX_RHO = 0.8
LIST_BAR = PassBar(min_t=2.0)


def _show(v) -> dict:
    return {"passed": v.passed, "t": v.t, "mean": v.mean, "periods": v.periods, "up": v.up_mean,
            "down": v.down_mean, "dates": v.n_dates, "reasons": v.reasons}


def evaluate_cell(panel: pd.DataFrame, live: list[Signal], horizon: int) -> dict:
    regime = panel.groupby("date")["regime"].first()
    rho = I.max_correlation(panel, CANDIDATE, live)
    copy_ok = all(math.isfinite(r) and r <= MAX_RHO for r in rho.values())
    misses = I.mean_rank(panel, ["eps_surprise", "beat_streak"])
    beyond = judge(I.controlled_short(panel, CANDIDATE, misses, horizon), horizon, regime)
    bands = judge(I.controlled_short(panel, CANDIDATE, I.mean_rank(panel, ["squeeze_percentile"]), horizon),
                  horizon, regime)
    old, new = I.short_score(panel, live), I.short_score(panel, [*live, CANDIDATE])
    better = judge(I.list_return(panel, old, horizon) - I.list_return(panel, new, horizon),
                   horizon, regime, LIST_BAR)
    top20 = float((I.top_n_return(panel, old, panel["sector"], horizon)
                   - I.top_n_return(panel, new, panel["sector"], horizon)).mean())
    return {"rho": rho, "not_a_copy": copy_ok, "beyond_misses": _show(beyond),
            "better_list": _show(better), "top20_gain": top20, "info_bands_control": _show(bands),
            "passed": bool(copy_ok and beyond.passed and better.passed and top20 >= 0)}


def run(data_dir: str, years: float = 13.0, limit: int | None = None, out: str | None = None,
        progress=print, universes: tuple[str, ...] = ("all", "large")) -> dict:
    t0 = time.time()
    store = BarStore(data_dir)
    allbars = store._read_table("bars")
    cov = sessions.session_coverage(allbars)
    del allbars
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    n_eval, end = int(years * 252), days[-1]
    start, load = days[max(0, len(days) - n_eval)], days[max(0, len(days) - n_eval - 300)]
    secs = store._read_table("securities")
    common = secs[secs["type"] == "common"].drop_duplicates("ticker")
    tickers = sorted(set(store._ensure_bars_index()) & set(common["ticker"]))[:limit]
    bars = load_adjusted_bars(store, tickers, load, end, sessions=set(days))
    bench = load_benchmark(store, load, end, sessions=set(days))
    events = load_event_tables(data_dir)
    if events is None:
        raise SystemExit("no event tables — run scripts/backfill_events.py")
    progress(f"{len(tickers)} tickers {start}..{end} loaded ({time.time() - t0:.0f}s)")
    reg = full_registry()
    result = {"end": end, "cells": {}}
    for name in universes:
        uni = universe(name)
        cells = {b: [reg.get(s) for s in names] for (u, b), names in CELLS.items() if u == name}
        cols = sorted({s.column for sigs in cells.values() for s in sigs}
                      | {"eps_surprise", "beat_streak", "squeeze_percentile"})
        panel = build_lab_panel(bars, bench, cols, horizons=tuple(BUCKET_HORIZONS[b][0] for b in cells),
                                keep_from=start, events=events, min_market_cap=uni.min_market_cap,
                                shares=share_counts(secs) if uni.min_market_cap > 0 else None)
        # the same formula as hold_signals.add_hold_signals
        panel["tight_beats"] = (_rank(panel, -panel["squeeze_percentile"]) + _rank(panel, panel["beat_streak"])) / 2
        panel["sector"] = panel["ticker"].map(common.set_index("ticker")["sector"])
        progress(f"{name}: panel {len(panel):,} rows, {panel['date'].nunique()} dates ({time.time() - t0:.0f}s)")
        for b, live in cells.items():
            r = result["cells"][f"{name} b{b}"] = evaluate_cell(panel, live, BUCKET_HORIZONS[b][0])
            progress(f"{name} b{b}: {'PASS' if r['passed'] else 'fail'} ({time.time() - t0:.0f}s)")
        del panel
    path = out or os.path.join(data_dir, "lab", "runs", f"{end}_increment{'_' + universes[0] if len(universes) == 1 else ''}.json")
    with open(path, "w") as f:
        json.dump(result, f, indent=1)
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--universe", choices=("all", "large"))
    ap.add_argument("--out")
    a = ap.parse_args()
    r = run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), limit=a.limit, out=a.out,
            universes=(a.universe,) if a.universe else ("all", "large"),
            progress=lambda m: print(m, flush=True))
    print(json.dumps(r, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
