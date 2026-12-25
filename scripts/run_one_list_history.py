# scripts/run_one_list_history.py
"""The home page's exact rule (barstore.focus: the 10 strongest of the 5-session short list) replayed
over the lab's 13 years. Descriptive, not a test: its signals were chosen on this history.

Also: 5%+ one-day jumps against equally jumpy stocks (ATR deciles) the same day.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_one_list_history.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import pandas as pd                                               # noqa: E402

from barstore import sessions                                    # noqa: E402
from barstore.lab.catalog import full_registry                   # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.increment import side_score, top_n             # noqa: E402
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, market_regime)
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402
from run_conviction_check import LISTS                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEARS, TOP = 13.0, 10


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    cov = sessions.session_coverage(store._read_table("bars"))
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    n = int(YEARS * 252)
    start, load = days[-n], days[-n - 300]
    secs = store._read_table("securities")
    common = secs[secs["type"] == "common"].drop_duplicates("ticker")
    tickers = sorted(set(store._ensure_bars_index()) & set(common["ticker"]))
    bars = load_adjusted_bars(store, tickers, load, days[-1], sessions=set(days))
    bench = load_benchmark(store, load, days[-1], sessions=set(days))
    reg = full_registry()
    sigs = [reg.get(s) for s in LISTS["all"][(3, "short")]]
    p = build_lab_panel(bars, bench, sorted({s.column for s in sigs} | {"ret_1d", "atr_pct"}), horizons=(5,),
                        keep_from=start, events=load_event_tables(data_dir))
    del bars
    p["sector"] = p["ticker"].map(common.set_index("ticker")["sector"])
    print(f"panel {len(p):,} rows ({time.time() - t0:.0f}s)", flush=True)
    regime, spy = market_regime(bench), benchmark_forward_returns(bench, (5,))[5]
    score = side_score(p, sigs, "short")
    g = p.loc[top_n(p, score, p["sector"])].assign(score=score)
    g = g.sort_values(["date", "score"], ascending=[True, False]).groupby("date").head(TOP)
    g = g.dropna(subset=["fwd_5d"])
    g["ret"] = -g["fwd_5d"].astype("float64")
    d = pd.DataFrame({"ret": g.groupby("date")["ret"].mean(), "avg": g.groupby("date")["mkt_5"].first().astype("float64"),
                      "win": g["ret"].gt(0).groupby(g["date"]).mean(), "worst": g.groupby("date")["ret"].min()})
    d["vs_spy"], d["vs_avg"] = d["ret"] + spy.reindex(d.index), d["ret"] + d["avg"]
    by = d.groupby(d.index.str[:4])
    table = pd.DataFrame({"ret": by["ret"].mean(), "vs_spy": by["vs_spy"].mean(), "vs_avg": by["vs_avg"].mean(),
                          "win": by["win"].mean(), "worst_list": by["ret"].min(), "worst_pick": by["worst"].min()})
    weekly = d.iloc[::5]                              # lists that do not overlap
    out = {"end": days[-1], "picks": int(len(g)), "years": table.to_dict("index"), "win": float(g["ret"].gt(0).mean()),
           "median_pick": float(g["ret"].median()), "weekly_up": float((weekly["ret"] > 0).mean()),
           "weekly_beat_spy": float((weekly["vs_spy"] > 0).mean())}
    for k in ("ret", "vs_spy", "vs_avg"):
        v = judge(d[k], 5, regime)
        out[k] = {"mean": v.mean, "t": v.t, "positive_periods": v.positive_periods, "up": v.up_mean, "down": v.down_mean, "passed": bool(v.passed)}
    dec = p.groupby("date")["atr_pct"].rank(pct=True).mul(10).clip(upper=9.999) // 1
    w = p["w_fwd_5"].astype("float64")
    peer = w.groupby([p["date"], dec]).transform("mean")
    jump = p["ret_1d"] >= 0.05
    v = judge((peer - w)[jump].groupby(p.loc[jump, "date"]).mean(), 5, regime)
    out["jump_vs_equally_jumpy"] = {"mean": v.mean, "t": v.t, "positive_periods": v.positive_periods, "up": v.up_mean, "down": v.down_mean, "passed": bool(v.passed)}
    i = g.index
    v = judge((peer.loc[i] - w.loc[i]).groupby(p.loc[i, "date"]).mean(), 5, regime)
    out["list_vs_equally_jumpy"] = {"mean": v.mean, "t": v.t, "positive_periods": v.positive_periods, "up": v.up_mean, "down": v.down_mean, "passed": bool(v.passed)}
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_one_list.json"), "w") as f:
        json.dump(out, f, indent=1, default=float)
    print((table * 100).round(2).to_string())
    print({k: v for k, v in out.items() if k != "years"})
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
