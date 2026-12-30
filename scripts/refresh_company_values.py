# scripts/refresh_company_values.py
"""Value every company at the latest close (barstore.company_values) and store it in securities.parquet. Runs first in
scripts/pipeline.sh, before anything that reads a market value. No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/refresh_company_values.py
"""
from __future__ import annotations

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore.company_values import reprice                       # noqa: E402

BACK = 60                   # days of prices: longer than any gap between two weekly downloads


def run(data_dir: str) -> dict:
    def read(name, **kw):
        return pd.read_parquet(os.path.join(data_dir, name), **kw)
    path = os.path.join(data_dir, "securities.parquet")
    secs, facts = pd.read_parquet(path), read(os.path.join("fundamentals", "facts.parquet"))
    last = str(read("bars.parquet", columns=["date"], filters=[("ticker", "==", "SPY")])["date"].astype(str).max())
    start = (pd.Timestamp(last) - pd.Timedelta(days=BACK)).strftime("%Y-%m-%d")
    b = read("bars.parquet", columns=["ticker", "date", "close"], filters=[("date", ">=", start), ("date", "<=", last)])
    b = b[b["ticker"].isin(set(facts["ticker"]))].drop_duplicates(["ticker", "date"], keep="last")
    new = reprice(secs, facts, b.pivot(index="date", columns="ticker", values="close"), read("corporate_actions.parquet"))
    both = (secs["market_cap"] > 0) & (new["market_cap"] > 0)
    moved = (new["market_cap"][both] / secs["market_cap"][both] - 1).abs()
    new.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)
    out = {"as_of": last, "companies": int(facts["ticker"].nunique()), "changed": int((moved > 1e-9).sum()), "over_10pct": int((moved > 0.10).sum())}
    print("company values", out)
    return out


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(root, "data")))
