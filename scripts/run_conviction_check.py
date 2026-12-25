# scripts/run_conviction_check.py
"""Pre-registered: do the parts of the conviction score pick better tested leads?
(docs/superpowers/specs/2026-12-24-conviction-check-design.md)

The two universes can run side by side; --judge then pools their daily series:
    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_conviction_check.py --universe all|large [--limit N]
    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_conviction_check.py --judge
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import conviction_check as C                   # noqa: E402
from barstore.lab.catalog import full_registry                   # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.panel import (build_lab_panel, load_adjusted_bars, load_benchmark,  # noqa: E402
                                market_regime)
from barstore.lab.registry import BUCKET_HORIZONS                # noqa: E402
from barstore.lab.universes import share_counts, universe        # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REV = ["reversal_1d", "reversal_3d", "reversal_5d"]
LISTS = {
    "all": {(2, "long"): ["sue_yoy", "beat_streak"],
            (2, "short"): [*REV, "reversal_10d", "max_daily_return", "return_skew", "mfi_reversal",
                           "earnings_surprise", "beat_streak"],
            (3, "short"): [*REV, "reversal_10d", "return_skew", "mfi_reversal", "earnings_surprise"],
            (4, "short"): [*REV, "mfi_reversal"]},
    "large": {(2, "long"): ["beat_streak"], (3, "long"): ["beat_streak"],
              (2, "short"): [*REV, "earnings_surprise", "beat_streak"],
              (3, "short"): [*REV, "earnings_surprise", "beat_streak"],
              (4, "short"): ["reversal_3d", "earnings_surprise", "beat_streak"]},
}
EXTRA = {"eps_surprise", "days_since_report", "insider_buyers_30", "atr_pct", "log_dollar_volume"}


def build(data_dir: str, name: str, out_dir: str, years: float = 13.0, limit: int | None = None,
          progress=print) -> str:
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
    uni, reg = universe(name), full_registry()
    lists = {k: [reg.get(s) for s in v] for k, v in LISTS[name].items()}
    cols = sorted({s.column for v in lists.values() for s in v} | EXTRA)
    panel = build_lab_panel(bars, bench, cols, horizons=tuple(sorted({BUCKET_HORIZONS[b][0] for b, _ in lists})),
                            keep_from=start, events=events, min_market_cap=uni.min_market_cap,
                            shares=share_counts(secs) if uni.min_market_cap > 0 else None)
    del bars
    panel["sector"] = panel["ticker"].map(common.set_index("ticker")["sector"])
    progress(f"{name}: panel {len(panel):,} rows, {panel['date'].nunique()} dates ({time.time() - t0:.0f}s)")
    parts = []
    for (b, side), sigs in lists.items():
        h = BUCKET_HORIZONS[b][0]
        s = C.list_series(panel, sigs, side, h, C.report_within(panel, events.earnings, h))
        parts.append(s.rename_axis("date").reset_index().assign(universe=name, bucket=b, side=side, horizon=h))
        progress(f"{name} b{b} {side} done ({time.time() - t0:.0f}s)")
    path = os.path.join(out_dir, f"{end}_conviction_{name}.parquet")
    pd.concat(parts, ignore_index=True).to_parquet(path, index=False)
    return path


def judge_all(data_dir: str, out_dir: str) -> dict:
    files = [sorted(glob.glob(os.path.join(out_dir, f"*_conviction_{u}.parquet")))[-1] for u in LISTS]
    ends = {os.path.basename(f).split("_")[0] for f in files}
    if len(ends) != 1:
        raise SystemExit(f"the two universes end on different days: {sorted(ends)}")
    end = ends.pop()
    d = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    bench = load_benchmark(BarStore(data_dir), "0000-01-01", end)
    regime = market_regime(bench)
    close = bench.drop_duplicates("date").sort_values("date").set_index("date")["close"]
    above = (close > close.rolling(50).mean()).iloc[49:]
    out = {"end": end, "pooled": {}, "lists": {}}

    def both(g: pd.DataFrame, side: str, h: int) -> dict:
        r = {p: C.name_verdict(g[p], h, regime) for p in (*C.ORDERINGS, *C.NAME_PARTS)}
        r["market_fit"] = C.day_type_verdict(g["level"].dropna(), above if side == "long" else ~above, h)
        return r

    for side, g in d.groupby("side"):
        mean = g.groupby("date")[[*C.ORDERINGS, *C.NAME_PARTS, "level"]].mean()
        out["pooled"][side] = both(mean, side, int(g["horizon"].max()))
    for (u, b, side), g in d.groupby(["universe", "bucket", "side"]):
        out["lists"][f"{u} b{b} {side}"] = both(g.set_index("date"), side, int(g["horizon"].iloc[0]))
    with open(os.path.join(out_dir, f"{end}_conviction.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", choices=tuple(LISTS))
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out-dir")
    a = ap.parse_args()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    out_dir = a.out_dir or os.path.join(data_dir, "lab", "runs")
    if a.universe:
        build(data_dir, a.universe, out_dir, limit=a.limit, progress=lambda m: print(m, flush=True))
    if a.judge:
        r = judge_all(data_dir, out_dir)
        for k, v in {**{f"POOLED {s}": x for s, x in r["pooled"].items()}, **r["lists"]}.items():
            print(k)
            for part, x in v.items():
                print(f"  {part:14s} {x['verdict']:12s} t {x.get('t', float('nan')):6.2f}  "
                      f"{x.get('bp_per_day', float('nan')):7.2f} bp/day  {x['dates']} dates")
    return 0


if __name__ == "__main__":
    sys.exit(main())
