# scripts/repair_split_dates.py
"""Move splits the vendor dated on the wrong session (barstore.adjust.split_dates). No API calls.
Lists what it would change; --apply writes, after copying corporate_actions.parquet aside.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/repair_split_dates.py [--apply]
"""
from __future__ import annotations

import datetime as dt
import os
import shutil
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adjust.split_dates import corrections              # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(data_dir: str, apply: bool = False) -> pd.DataFrame:
    path = os.path.join(data_dir, "corporate_actions.parquet")
    actions = pd.read_parquet(path)
    names = actions.loc[actions["type"] == "split", "ticker"].unique().tolist()
    bars = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "open", "close"], filters=[("ticker", "in", names)])
    fix = corrections(actions, bars)
    print(f"{len(fix)} of {int((actions['type'] == 'split').sum())} splits are dated on the wrong session")
    if apply and len(fix):
        shutil.copy2(path, os.path.join(data_dir, f"corporate_actions.backup-{dt.date.today().isoformat()}-split-dates.parquet"))
        actions.loc[fix.index, "ex_date"] = fix["shows_on"]
        actions.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
        print("applied")
    return fix


if __name__ == "__main__":
    out = run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), "--apply" in sys.argv)
    print(out.sort_values("ex_date").tail(30).to_string())
