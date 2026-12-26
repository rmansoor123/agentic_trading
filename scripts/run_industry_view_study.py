# scripts/run_industry_view_study.py
"""What the industry page's ranking has been worth -> data/lab/runs/<date>_industry_view.json.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_industry_view_study.py

Industries ranked by their return from 126 to 21 sessions ago (barstore.macro.industry); the strongest and
weakest fifth against the average industry, entered at the next close. t is the mean over staggered
non-overlapping samples. Split by whether the average industry was above its 200-day average that day.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore.macro import industry as I                          # noqa: E402

PERIODS = [("2000", "2005"), ("2006", "2010"), ("2011", "2015"), ("2016", "2020"), ("2021", "2026")]


def t_stat(x: pd.Series, h: int) -> float:
    return float(np.mean([p.mean() / p.std() * np.sqrt(len(p)) for p in (x.iloc[k::h] for k in range(0, h, 3)) if len(p) > 2]))


def study(ind: pd.DataFrame) -> dict:
    x = ind[(ind["level"] == "industry") & (ind["date"].astype(str) >= "1999-01-01")]
    level = x.pivot(index="date", columns="group", values="index_ew").where(x.pivot(index="date", columns="group", values="n") >= I.MIN_MEMBERS)
    level.index = level.index.astype(str)
    rank, up = I.momentum(level).rank(axis=1, pct=True), I.tide(level) > 0
    out = {"days": int(len(level)), "first": "2000-01-01", "last": level.index[-1], "up_share": float(up.loc["2000":].mean()), "horizons": {}}
    for h in (21, 63):
        f = level.shift(-1 - h) / level.shift(-1) - 1
        rel = f.sub(f.mean(axis=1), axis=0)
        legs = {"strong": rel.where(rank > I.TOP).mean(axis=1), "weak": rel.where(rank <= I.BOTTOM).mean(axis=1)}
        legs["gap"] = legs["strong"] - legs["weak"]
        out["horizons"][str(h)] = {}
        for k, s in legs.items():
            s = s.loc["2000":].dropna()
            u = up.reindex(s.index)
            out["horizons"][str(h)][k] = {
                "all": float(s.mean()), "t": t_stat(s, h), "up": float(s[u].mean()), "up_t": t_stat(s[u], h), "up_right": float((s[u] > 0).mean()),
                "down": float(s[~u].mean()), "down_t": t_stat(s[~u], h), "up_periods": [float(s[u].loc[a:b + "-12-31"].mean()) for a, b in PERIODS]}
    return out


if __name__ == "__main__":
    data = os.environ.get("BARSTORE_DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "data"))
    r = study(pd.read_parquet(os.path.join(data, "macro", "industries.parquet"), columns=["level", "group", "date", "n", "index_ew"]))
    path = os.path.join(data, "lab", "runs", f"{dt.date.today().isoformat()}_industry_view.json")
    with open(path, "w") as fh:
        json.dump(r, fh, indent=1)
    print(json.dumps(r, indent=1))
