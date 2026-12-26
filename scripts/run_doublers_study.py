# scripts/run_doublers_study.py
"""What stocks looked like a year before they doubled: spec docs/superpowers/specs/2026-12-26-themes-design.md (second step)

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_doublers_study.py

Writes data/lab/runs/<last session>_doublers.json."""
from __future__ import annotations

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import doublers as D                                # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402

START = "2007-06-01"


def load(data_dir: str):
    """(price tables, closes in today's shares, growth by quarter, industry by ticker) of common stocks that have statements."""
    def read(name, **k):
        return pd.read_parquet(os.path.join(data_dir, name), **k)
    q = read("fundamentals/quarters.parquet")
    s = read("securities.parquet").drop_duplicates("ticker").set_index("ticker")
    s = s[s["type"].eq("common") & s.index.isin(q["ticker"].unique())]
    days = sorted(read("bars.parquet", columns=["date"], filters=[("ticker", "==", "SPY"), ("date", ">=", START)])["date"].astype(str).unique())
    w = fast_bars.tables(data_dir, list(s.index), days[0], days[-1], days, true_dividends=True)
    split = pd.DataFrame(1.0, index=w["close"].index, columns=w["close"].columns)
    a = read("corporate_actions.parquet", filters=[("type", "==", "split")])
    for t, ex, v in zip(a["ticker"], a["ex_date"].astype(str), a["value"].astype(float)):
        if t in split.columns and v > 0 and ex <= days[-1]:
            split.loc[split.index < ex, t] /= v
    return w, w["raw_close"] * split, D.growth(q), s["industry"].replace("", None).dropna()


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", "data")
    w, split_close, known, industry = load(data_dir)
    held, rows = w["close"].ffill(), []              # a stock that stops trading keeps its last price
    days = list(held.index)
    for d in D.snapshot_days(days):
        if d < "2009-06-01":
            continue
        f = D.signs(d, w, split_close, known, industry)
        f["ahead"] = held.iloc[days.index(d) + D.AHEAD][f.index] / held.loc[d, f.index] - 1
        rows.append(f.assign(day=d, ticker=f.index))
    rows = pd.concat(rows, ignore_index=True).dropna(subset=["ahead"])
    out = {"end": days[-1], "stocks": int(rows["ticker"].nunique()), "snapshots": int(rows["day"].nunique()), "rows": len(rows), "from": rows["day"].min(), "to": rows["day"].max(), "signs": D.measure(rows)}
    print({k: v for k, v in out.items() if k != "signs"}, f"doubled {(rows['ahead'] >= 1).mean():.1%} halved {(rows['ahead'] <= -.5).mean():.1%} largest {rows.nlargest(5, 'ahead')[['ticker', 'day', 'ahead']].values.tolist()}")
    for r in out["signs"]:
        if "double" in r:
            print(f"{r['sign']:26s} {r['a_time']:5.0f} at a time | doubles {r['double']:.1%} (all {r['base_double']:.1%}, x{r['lifts'][0]:.1f} x{r['lifts'][1]:.1f}) halves {r['halve']:.1%} ({r['base_halve']:.1%}) | mean {r['mean']:+.1%} ({r['base_mean']:+.1%}) median {r['median']:+.1%} ({r['base_median']:+.1%}) better {r['wins']:.0%} {'USEFUL' if r['useful'] else ''}")
        else:
            print(r)
    with open(os.path.join(data_dir, "lab", "runs", f"{out['end']}_doublers.json"), "w") as f:
        json.dump(out, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
