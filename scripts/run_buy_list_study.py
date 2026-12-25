# scripts/run_buy_list_study.py
"""Which buy list to show beside the shorts (specs/2026-12-25-buy-list-design.md). No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_buy_list_study.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore import practice as P, sessions                     # noqa: E402
from barstore.lab import bad_prices as B                         # noqa: E402
from barstore.lab.catalog import full_registry                   # noqa: E402
from barstore.lab.event_signals import load_event_tables         # noqa: E402
from barstore.lab.increment import side_score, top_n             # noqa: E402
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel, load_adjusted_bars,  # noqa: E402
                                load_benchmark, market_regime)
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDS, TOP, MIN_DV = (5, 21), 10, 20e6
EARN = ["sue_yoy", "beat_streak", "earnings_surprise", "earnings_reaction"]
LEAD = ["momentum_12_1", "momentum_6_1", "rs_vs_spy_126", "rs_vs_industry_63", "near_52w_high"]
RULES = {"earnings": EARN, "leaders": LEAD,
         "steady leaders": ["momentum_12_1", "near_52w_high", "trend_quality", "low_atr", "low_downside_vol"],
         "earnings leaders": EARN + LEAD,
         "dip in earnings leader": ["momentum_6_1", "beat_streak", "sue_yoy", "reversal_5d", "reversal_1d"],
         "mirror of shorts": list(P.SIGNALS)}


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = BarStore(data_dir)
    cov = sessions.session_coverage(store._read_table("bars"))
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index)
    start, load = days[-13 * 252], days[-13 * 252 - 300]
    secs = store._read_table("securities")
    common = secs[secs["type"] == "common"].drop_duplicates("ticker")
    tickers = sorted(set(store._ensure_bars_index()) & set(common["ticker"]))
    bars = load_adjusted_bars(store, tickers, load, days[-1], sessions=set(days))
    bench = load_benchmark(store, load, days[-1], sessions=set(days))
    reg = full_registry()
    cols = sorted({reg.get(s).column for r in RULES.values() for s in r} | {"log_dollar_volume"})
    p = build_lab_panel(bars, bench, cols, horizons=HOLDS, keep_from=start, events=load_event_tables(data_dir))
    p["sector"] = p["ticker"].map(common.set_index("ticker")["sector"])
    print(f"panel {len(p):,} rows ({time.time() - t0:.0f}s)", flush=True)
    regime, spy = market_regime(bench), benchmark_forward_returns(bench, HOLDS)
    by = {t: g.set_index("date") for t, g in bars.groupby("ticker")}
    del bars
    pos = {d: i for i, d in enumerate(days)}
    splits = B.split_dates(store._read_table("corporate_actions"))
    q = p[np.exp(p["log_dollar_volume"].astype("float64")) >= MIN_DV]
    out: dict = {"end": days[-1]}
    for name, sigs in RULES.items():
        score = side_score(p, [reg.get(s) for s in sigs], "long")
        g = q.loc[top_n(q, score[q.index], q["sector"])]
        g = g.assign(score=score[g.index]).sort_values(["date", "score", "ticker"], ascending=[True, False, True]).groupby("date").head(TOP)
        for h in HOLDS:
            x = g.dropna(subset=[f"fwd_{h}d"])
            bad = []
            for t, d in zip(x["ticker"], x["date"]):
                b = by[t].reindex(days[pos[d]:pos[d] + 1 + h]).dropna(subset=["open", "close"])
                bad.append(B.why_bad(b.index, b["open"], b["close"], b["volume"], splits.get(t, [])) is not None)
            x = x[~np.array(bad)]
            r = x[f"fwd_{h}d"].astype("float64")
            lst = r.groupby(x["date"]).mean()
            avg = x.groupby("date")[f"mkt_{h}"].first().astype("float64")
            vs = {"raw": lst, "spy": lst - spy[h].reindex(lst.index), "avg": lst - avg}
            c = {"picks": int(len(x)), "dropped": int(sum(bad)), "win": float((r > 0).mean()), "median": float(r.median()),
                 "worst": float(r.min()), "worst_list": float(lst.min())}
            for k, s in vs.items():
                v = judge(s.dropna(), h, regime)
                c[k] = {"mean": float(v.mean), "t": float(v.t), "periods": v.positive_periods, "up": float(v.up_mean), "down": float(v.down_mean), "passed": bool(v.passed)}
            c["years"] = {y: round(float(z), 4) for y, z in vs["spy"].groupby(vs["spy"].index.str[:4]).mean().items()}
            out[f"{name}/{h}"] = c
            print(f"{name:23s}{h:3d}d win {c['win']:.0%} worst {c['worst']:.0%} list {c['worst_list']:.0%} | " + " | ".join(
                f"{k} {c[k]['mean']:+.2%} t {c[k]['t']:.1f} {c[k]['periods']}/5 up {c[k]['up']:+.1%} dn {c[k]['down']:+.1%}{' PASS' if c[k]['passed'] else ''}" for k in vs), flush=True)
            print("     years vs SPY " + " ".join(f"{y[2:]}:{z:+.1%}" for y, z in c["years"].items()), flush=True)
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_buy_list.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
