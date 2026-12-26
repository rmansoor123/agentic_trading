# scripts/run_industry_correlation_study.py
"""Does an industry's correlation with the indexes say what comes next? Spec docs/superpowers/specs/2026-12-25-industry-correlation-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_industry_correlation_study.py
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore.lab.panel import load_benchmark, market_regime      # noqa: E402
from barstore.lab.verdict import judge, pass_t                    # noqa: E402
from barstore.macro import correlation as X                       # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402

DATA = os.environ.get("BARSTORE_DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
START, SPLIT = "2000-01-01", "2013-01-01"


def verdict(s: pd.Series, h: int, regime: pd.Series, two_sided: bool = False) -> dict:
    s = s.loc[START:].dropna()
    side = -1 if two_sided and s.mean() < 0 else 1
    v = judge(side * s, h, regime)
    mid = len(s) // 2
    halves = [float(s.iloc[:mid].mean()), float(s.iloc[mid:].mean())]
    return {"mean": float(s.mean()), "t": float(v.t) * side, "days": len(s), "periods": v.positive_periods, "up": float(v.up_mean) * side, "down": float(v.down_mean) * side, "halves": halves,
            "passed": bool(v.passed and min(side * x for x in halves) > 0)}


def main() -> int:
    ind = pd.read_parquet(os.path.join(DATA, "macro", "industries.parquet"), columns=["level", "group", "date", "n", "index_ew"], filters=[("date", ">=", "1998-06-01")])
    lv, sec = X.levels(ind), X.levels(ind, "sector")
    spy = load_benchmark(BarStore(DATA), lv.index[0], lv.index[-1]).drop_duplicates("date").set_index("date")["close"].reindex(lv.index)
    regime = market_regime(spy.rename("close").rename_axis("date").reset_index())
    r, m = lv.pct_change(fill_method=None), spy.pct_change(fill_method=None)
    corr, beta = X.against(r, m, X.NOW)
    old = X.against(r, m, X.PAST)[0].shift(X.NOW)
    drop = (corr - old).rank(axis=1, pct=True)
    past = lv / lv.shift(X.NOW) - 1
    ahead = past.sub(spy / spy.shift(X.NOW) - 1, axis=0)

    def fwd(x, h):
        return x.shift(-1 - h) / x.shift(-1) - 1

    out: dict = {"end": lv.index[-1], "tests": {}}

    def put(name, s, h, two=False):
        v = out["tests"][f"{name}/{h}"] = verdict(s, h, regime, two)
        print(f"{name:34s} {h:3d}d mean {v['mean']:+.3%} t {v['t']:+.1f} {v['periods']}/5 up {v['up']:+.3%} dn {v['down']:+.3%} halves {v['halves'][0]:+.3%} {v['halves'][1]:+.3%} n{v['days']} {'PASS' if v['passed'] else ''}")

    def timing(signal, h):
        f = fwd(spy, h)
        z = (signal - signal.rolling(X.HISTORY, min_periods=378).mean()) / signal.rolling(X.HISTORY, min_periods=378).std()
        return z.clip(-3, 3) * (f - f.loc[START:].mean())
    level = X.percentile(corr.mean(axis=1))
    for h in (21, 63):
        f = fwd(lv, h)
        rel = f.sub(f.mean(axis=1), axis=0)
        put("P1 togetherness -> SPY", (level - 0.5) * 2 * (fwd(spy, h) - fwd(spy, h).loc[START:].mean()), h, True)
        put("P2 broke away up, buy", rel.where((drop <= 0.2) & (ahead > 0)).mean(axis=1), h)
        put("P3 broke away down, short", -rel.where((drop <= 0.2) & (ahead < 0)).mean(axis=1), h)
        rk = corr.rank(axis=1, pct=True)
        put("P5 least correlated, buy", rel.where(rk <= 0.2).mean(axis=1), h)
        put("P5 most correlated, short", -rel.where(rk > 0.8).mean(axis=1), h)
        sr = sec / sec.shift(X.NOW) - 1
        put("P7 defensives ahead -> SPY (-)", -timing(sr[list(X.DEFENSIVE)].mean(axis=1) - sr[list(X.CYCLICAL)].mean(axis=1), h), h)
    gap = (lv / lv.shift(5) - 1) - beta.mul(spy / spy.shift(5) - 1, axis=0)
    gk = gap.rank(axis=1, pct=True)
    for h in (5, 21):
        f = fwd(lv, h)
        rel = f.sub(f.mean(axis=1), axis=0)
        put("P4 lagged SPY, buy", rel.where(gk <= 0.2).mean(axis=1), h)
        put("P4 ran past SPY, short", -rel.where(gk > 0.8).mean(axis=1), h)
    lead = {}
    for g in lv:
        s = timing(gap[g], 5)
        a, b = s.loc[START:SPLIT].dropna(), s.loc[SPLIT:].dropna()
        if len(a) > 1500 and len(b) > 1500:
            lead[g] = (pass_t(a, 5), pass_t(b, 5))
    chosen = {g: v for g, v in lead.items() if abs(v[0]) >= 3}
    kept = {g: v for g, v in chosen.items() if v[1] * np.sign(v[0]) >= 3}
    out["leaders"] = {"tried": len(lead), "chosen": chosen, "held": kept, "agree": float(np.corrcoef(*np.array(list(lead.values())).T)[0, 1]),
                      "strongest": dict(sorted(lead.items(), key=lambda kv: -abs(kv[1][0]))[:8])}
    print("P6", json.dumps(out["leaders"], indent=0, default=float))
    base = {h: float(fwd(spy, h).loc[START:].mean()) for h in (21, 63)}
    band = pd.cut(level.loc[START:], [0, 0.2, 0.8, 1], labels=["low", "middle", "high"], include_lowest=True)
    out["bands"] = {str(h): {k: float(v) for k, v in fwd(spy, h).loc[START:].groupby(band, observed=True).mean().items()} | {"all": base[h]} for h in (21, 63)}
    print(out["bands"])
    with open(os.path.join(DATA, "lab", "runs", f"{lv.index[-1]}_industry_correlation.json"), "w") as fh:
        json.dump(out, fh, indent=1, default=float)
    return 0


if __name__ == "__main__":
    sys.exit(main())
