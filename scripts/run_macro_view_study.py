"""What the macro view (barstore.macro.view) has said about SPY since 2008: next-month return and the
chance of a close 5%+ lower within the month, by label and period.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_macro_view_study.py     # ~1 minute
"""
import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from precompute_morning import ROOT, fresh_series, last_session   # noqa: E402
from barstore.lab.panel import load_adjusted_bars                 # noqa: E402
from barstore.macro import view as V                              # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402

data = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
last = last_session(data)
px = load_adjusted_bars(BarStore(data), V.TICKERS, "2003-01-01", last).pivot(index="date", columns="ticker", values="close")
px.index = px.index.astype(str)
px = px[px["SPY"].notna()]
b = pd.read_parquet(os.path.join(data, "macro", "breadth.parquet"))
series, stale = fresh_series(data)
_, score = V.scores(V.checks(px, series, pd.Series(b["pct_above_200"].to_numpy(), index=b["date"].astype(str))))
score = score.loc["2008":]
spy = px["SPY"]
low = spy[::-1].rolling(V.MONTH).min()[::-1].shift(-1)
d = pd.DataFrame({"label": score.map(V.label), "ret": spy.shift(-V.MONTH) / spy - 1,
                  "fell5": np.where(low.isna(), np.nan, low / spy - 1 < -0.05)}).dropna().loc["2008":]
rows = []
for a, z in (("2008", "2009"), ("2010", "2014"), ("2015", "2019"), ("2020", "2022"), ("2023", "2026"), ("2010", "2026"), ("2008", "2026")):
    for k, g in d.loc[a:z + "-12-31"].groupby("label"):
        rows.append({"period": f"{a}-{z}", "label": k, "days": len(g), "ret": float(g["ret"].mean()),
                     "up": float((g["ret"] > 0).mean()), "fell5": float(g["fell5"].mean())})
print(pd.DataFrame(rows).round(3).to_string(), "\nnot refreshed:", stale)
out = os.path.join(data, "lab", "runs", f"{dt.date.today()}_macro_view.json")
with open(out, "w") as f:
    json.dump({"last": last, "rows": rows}, f, indent=1)
