# scripts/run_fallen_leaders.py
"""Fallen leaders as a short: follow-up of specs/2026-12-25-drops-that-bounce-design.md. No API calls.

    BARSTORE_DATA_DIR=./data STUDY_CACHE=prices.pkl .venv/bin/python scripts/run_fallen_leaders.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

from barstore.lab import bad_prices as B                         # noqa: E402
from barstore.lab.panel import market_regime                     # noqa: E402
from barstore.lab.verdict import judge                           # noqa: E402
from barstore.movers import earnings_sessions                    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    t0 = time.time()
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    days, bench, W = pd.read_pickle(os.environ["STUDY_CACHE"])        # written by run_bounce_study.py
    D, regime = np.array(days), market_regime(bench)
    spy = bench.drop_duplicates("date").set_index("date").reindex(days)
    dv = (W["raw_close"] * W["volume"]).rolling(20, min_periods=20).mean().shift(1)
    prev = W["close"].shift(1)
    ret = W["close"] / prev - 1
    ok = (W["raw_close"].shift(1) >= 5) & (dv >= 5e6) & ret.notna()
    ok &= (D >= "2014-01-01")[:, None]
    cols = W["close"].columns.to_numpy()
    r, c = np.nonzero((ok & (ret <= -0.10)).to_numpy())
    near = (prev / prev.rolling(252, min_periods=200).max()).to_numpy()[r, c]
    rep = earnings_sessions(pd.read_parquet(os.path.join(data_dir, "earnings.parquet")), days)
    m = pd.DataFrame({"i": r, "j": c, "date": D[r], "ticker": cols[c], "ret": ret.to_numpy()[r, c], "near": near, "dv": dv.to_numpy()[r, c]})
    m = m[m["near"] >= 0.80].reset_index(drop=True)
    m["reported"] = [k in rep for k in zip(m["ticker"], m["date"])]
    O, C, H, V = W["open"].to_numpy(float), W["close"].to_numpy(float), None, W["volume"].to_numpy(float)
    splits = B.split_dates(pd.read_parquet(os.path.join(data_dir, "corporate_actions.parquet")))
    bad = []
    for i, j, t in zip(m["i"], m["j"], m["ticker"]):
        s = slice(max(i - 1, 0), i + 22)
        k = ~np.isnan(O[s, j]) & ~np.isnan(C[s, j])
        bad.append(B.why_bad(D[s][k], O[s, j][k], C[s, j][k], V[s, j][k], splits.get(t, [])))
    print("bad prices", pd.Series(bad).value_counts().to_dict())
    m = m[pd.isna(pd.Series(bad))]
    for h in (5, 21):
        f = W["close"].shift(-h) / W["open"].shift(-1) - 1
        e = f.where(ok)
        e = e.clip(e.quantile(.01, axis=1), e.quantile(.99, axis=1), axis=0)
        m[f"raw_{h}"] = -f.to_numpy()[m["i"], m["j"]]                      # as traded: not clipped
        m[f"spy_{h}"] = m[f"raw_{h}"] + (spy["close"].shift(-h) / spy["open"].shift(-1) - 1).to_numpy()[m["i"]]
        m[f"avg_{h}"] = m[f"raw_{h}"] + e.mean(axis=1).to_numpy()[m["i"]]
    out = {}
    base = m["near"] >= 0.90
    cuts = {"all": base, "$20M+": base & (m.dv >= 20e6), "$100M+": base & (m.dv >= 100e6), "$20M+ on earnings": base & (m.dv >= 20e6) & m.reported,
            "$20M+ no earnings": base & (m.dv >= 20e6) & ~m.reported, "$20M+ within 5%": (m.near >= .95) & (m.dv >= 20e6),
            "$20M+ within 15%": (m.near >= .85) & (m.dv >= 20e6), "$20M+ 10-20% off the high": ~base & (m.dv >= 20e6), "$20M+ drop 15%+": base & (m.dv >= 20e6) & (m.ret <= -.15)}
    for name, sel in cuts.items():
        for h in (5, 21):
            g = m[sel].dropna(subset=[f"raw_{h}"])
            x = {"n": int(len(g)), "days": int(g.date.nunique()), "raw": float(g[f"raw_{h}"].mean()), "median": float(g[f"raw_{h}"].median()), "win": float((g[f"raw_{h}"] > 0).mean()),
                 "worst": float(g[f"raw_{h}"].min()), "p1": float(g[f"raw_{h}"].quantile(.01))}
            for k in ("raw", "spy", "avg"):
                v = judge(g.groupby("date")[f"{k}_{h}"].mean().sort_index(), h, regime)
                x["day_" + k] = {"trade": float(g[f"{k}_{h}"].mean()), "mean": float(v.mean), "t": float(v.t), "periods": v.positive_periods, "up": float(v.up_mean), "down": float(v.down_mean), "passed": bool(v.passed)}
            x["years"] = {y: round(float(z), 4) for y, z in g.groupby(g.date.str[:4])[f"spy_{h}"].mean().items()}
            out[f"{name}/{h}"] = x
            print(f"{name:26s}{h:3d}d n {x['n']:5d} raw {x['raw']:+.2%} (med {x['median']:+.2%}, win {x['win']:.0%}, worst {x['worst']:.0%}, p1 {x['p1']:.0%}) " + " | ".join(
                f"{k} {x['day_' + k]['trade']:+.2%} t {x['day_' + k]['t']:.1f} {x['day_' + k]['periods']}/5 up {x['day_' + k]['up']:+.1%} dn {x['day_' + k]['down']:+.1%}{' PASS' if x['day_' + k]['passed'] else ''}" for k in ("raw", "spy", "avg")))
    print("years, $20M+ 21d:", out["$20M+/21"]["years"])
    pk = pd.read_parquet(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_one_list_picks_20.parquet"))
    pk = pk[pk["bad"].isna()]
    a = (-pk.groupby("date")["fwd_5d"].mean())
    b = m[cuts["$20M+"].reindex(m.index)].groupby("date")["raw_5"].mean()
    z = pd.concat([a, b], axis=1).dropna()
    mk = (spy["close"].shift(-5) / spy["open"].shift(-1) - 1).reindex(z.index)
    print("correlation with the bigger-names shorts, 5 days: raw", round(z.corr().iloc[0, 1], 2), "against SPY", round(z.add(mk, axis=0).corr().iloc[0, 1], 2), "days", len(z))
    out["per_day"] = float(cuts["$20M+"].sum() / len(D[D >= "2014-01-01"]))
    print("a day:", round(out["per_day"], 2), "| latest:", m[cuts["$20M+"].reindex(m.index)].tail(12)[["date", "ticker", "ret", "near", "reported"]].to_string())
    with open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_fallen_leaders.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    b = json.load(open(os.path.join(data_dir, "lab", "runs", f"{days[-1]}_bounce.json")))
    print("insiders buy 63d by year vs SPY", b["insiders buy/63"]["years_vs_spy"])
    print(f"done ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
