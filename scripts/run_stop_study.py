# scripts/run_stop_study.py
"""Stops and bigger names on the one-list rule (specs/2026-12-25-stops-and-library-tests-design.md).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_stop_study.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab import bad_prices as B                       # noqa: E402
from barstore.lab.catalog import full_registry                   # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.increment import side_score, top_n             # noqa: E402
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, market_regime)
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.practice import stopped_return                     # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402
from run_conviction_check import LISTS                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOPS, SIZES, TOP, HOLD = (0.10, 0.20, 0.30, 0.50), (0.0, 20e6, 50e6), 10, 5


def cell(d: pd.Series, regime) -> dict:
    v = judge(d.dropna(), HOLD, regime)
    return {"mean": float(v.mean), "t": float(v.t), "periods": v.positive_periods, "up": float(v.up_mean),
            "down": float(v.down_mean), "passed": bool(v.passed)}


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    cov = sessions.session_coverage(store._read_table("bars"))
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    n = 13 * 252
    start, load = days[-n], days[-n - 300]
    secs = store._read_table("securities")
    common = secs[secs["type"] == "common"].drop_duplicates("ticker")
    tickers = sorted(set(store._ensure_bars_index()) & set(common["ticker"]))
    bars = load_adjusted_bars(store, tickers, load, days[-1], sessions=set(days))
    bench = load_benchmark(store, load, days[-1], sessions=set(days))
    reg = full_registry()
    sigs = [reg.get(s) for s in LISTS["all"][(3, "short")]]
    p = build_lab_panel(bars, bench, sorted({s.column for s in sigs} | {"log_dollar_volume"}), horizons=(HOLD,), keep_from=start,
                        events=load_event_tables(data_dir))
    p["sector"] = p["ticker"].map(common.set_index("ticker")["sector"])
    print(f"panel {len(p):,} rows ({time.time() - t0:.0f}s)", flush=True)
    regime, spy = market_regime(bench), benchmark_forward_returns(bench, (HOLD,))[HOLD]
    score = side_score(p, sigs, "short")
    by_ticker = {t: g.set_index("date") for t, g in bars.groupby("ticker")}
    del bars
    pos = {d: i for i, d in enumerate(days)}
    out: dict = {"end": days[-1]}
    splits = B.split_dates(store._read_table("corporate_actions"))
    dv = np.exp(p["log_dollar_volume"].astype("float64"))
    for size in SIZES:
        q = p[dv >= size]
        g = q.loc[top_n(q, score[q.index], q["sector"])]
        g = g.assign(score=score[g.index]).sort_values(["date", "score"], ascending=[True, False]).groupby("date").head(TOP)
        g = g.dropna(subset=["fwd_5d"])
        bad = []
        for t, d in zip(g["ticker"], g["date"]):
            b = by_ticker[t].reindex(days[pos[d]:pos[d] + 1 + HOLD]).dropna(subset=["open", "close"])
            bad.append(B.why_bad(b.index, b["open"], b["close"], b["volume"], splits.get(t, [])))
        g["bad"] = bad
        g[["date", "ticker", "score", "fwd_5d", "bad"]].to_parquet(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_one_list_picks_{int(size / 1e6)}.parquet"), index=False)
        dropped = g["bad"].value_counts().to_dict()
        print(f"dropped for bad prices: {dropped} of {len(g):,}")
        g = g[g["bad"].isna()]
        res = {"none": [], **{str(s): [] for s in STOPS}}
        for t, d in zip(g["ticker"], g["date"]):
            hold = days[pos[d] + 1:pos[d] + 1 + HOLD]
            b = by_ticker[t].reindex(hold).dropna(subset=["open", "high", "close"])
            o, h, c = (b[k].to_numpy(dtype=float) for k in ("open", "high", "close"))
            for k in res:
                res[k].append(np.nan if not len(o) else stopped_return(o, h, c, None if k == "none" else float(k)))
        avg = g.groupby("date")["mkt_5"].first().astype("float64")
        block = {"picks": int(len(g)), "dropped": dropped}
        for k, r in res.items():
            r = pd.Series(r, index=g.index)
            lst = r.groupby(g["date"]).mean()
            vs = lst + spy.reindex(lst.index)
            yr = {a: float(vs[(vs.index >= a) & (vs.index < b)].mean()) for a, b in (("2013", "2020"), ("2020", "2023"), ("2023", "2027"))}
            block[k] = {"raw": cell(lst, regime), "vs_spy": cell(vs, regime), "vs_avg": cell(lst + avg.reindex(lst.index), regime), "spans": yr,
                        "win": float((r > 0).mean()), "worst_pick": float(r.min()), "worst_list": float(lst.min()),
                        "p1": float(r.quantile(.01)), "years": {y: float(x) for y, x in vs.groupby(vs.index.str[:4]).mean().items()}}
            x = block[k]
            print(f"${size / 1e6:>3.0f}M stop {k:5s} raw {x['raw']['mean']:+.2%} (t {x['raw']['t']:.1f}) vs SPY {x['vs_spy']['mean']:+.2%} (t {x['vs_spy']['t']:.1f}, {x['vs_spy']['periods']}/5{', PASS' if x['vs_spy']['passed'] else ''}) "
                  f"vs avg {x['vs_avg']['mean']:+.2%} (t {x['vs_avg']['t']:.1f}{', PASS' if x['vs_avg']['passed'] else ''}) win {x['win']:.0%} worst pick {x['worst_pick']:.0%} worst list {x['worst_list']:.0%} spans "
                  + " ".join(f"{v:+.2%}" for v in yr.values()), flush=True)
        out[str(int(size))] = block
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_stops.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
