# scripts/repair_split_dates.py
"""Repair splits whose price jump sits on another day than the recorded one. Two different faults look
the same in our data, so the vendor's own price history decides (one API call a split):
  bars - its prices jump on the recorded day: our stored bars are wrong; take the vendor's rows;
  date - its prices jump where ours do: the recorded day is wrong; move it;
  left - it answers neither way, or has no data.
Lists what it would change. --apply writes the two files; copy them aside first (the caller's backup).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/repair_split_dates.py [--since 2013-01-01] [--apply]
"""
from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore.adapters.eodhd import EODHDAdapter                  # noqa: E402
from barstore.adjust.split_dates import corrections, shown_on     # noqa: E402
from update_daily import _PRICE_COLUMNS, _unexplained             # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def decide(ours: pd.DataFrame, theirs: pd.DataFrame, splits: pd.DataFrame, ex_date: str, shows: str, ratio: float):
    """('bars', replacement rows on `ours`' index) | ('date', None) | ('left', None)."""
    if theirs is None or theirs.empty:
        return "left", None
    theirs = theirs.sort_values("date")
    if shown_on(theirs, ex_date, ratio) == shows:
        return "date", None
    m = ours[["date", "close"]].reset_index().merge(theirs, on="date", suffixes=("_ours", ""))
    m = m[(m["close"] > 0) & ((m["close_ours"] / m["close"] - 1).abs() > 0.02)].set_index("index")
    fixed = ours.astype({c: float for c in _PRICE_COLUMNS})
    fixed.loc[m.index, _PRICE_COLUMNS] = m[_PRICE_COLUMNS].astype(float)
    if m.empty or _unexplained(fixed, splits) >= _unexplained(ours, splits) - 0.05:
        return "left", None
    return "bars", fixed.loc[m.index, _PRICE_COLUMNS]


def run(data_dir: str, adapter, since: str = "2013-01-01", apply: bool = False) -> pd.DataFrame:
    a_path, b_path = (os.path.join(data_dir, f"{n}.parquet") for n in ("corporate_actions", "bars"))
    actions, bars = pd.read_parquet(a_path), pd.read_parquet(b_path)
    splits = actions[actions["type"] == "split"]
    fix = corrections(actions, bars[["ticker", "date", "open", "close"]])
    fix = fix[fix["ex_date"] >= since]
    by = {t: g for t, g in bars[bars["ticker"].isin(set(fix["ticker"]))].groupby("ticker")}

    def one(r):
        lo, hi = ((pd.Timestamp(r.ex_date) + pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in (-20, 20))
        ours = by[r.ticker]
        ours = ours[(ours["date"] >= lo) & (ours["date"] <= hi)]
        try:
            theirs = adapter.fetch_eod(r.ticker, lo, hi)
        except Exception:                                        # noqa: BLE001 — unknown to the vendor: leave it
            return "left", None
        return decide(ours, theirs, splits[splits["ticker"] == r.ticker], r.ex_date, r.shows_on, r.value)
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(one, fix.itertuples()))
    fix["fix"] = [g[0] for g in got]
    fix["rows"] = [0 if g[1] is None else len(g[1]) for g in got]
    if apply:
        rows = [g[1] for g in got if g[1] is not None]
        if rows:
            new = pd.concat(rows)
            new = new[~new.index.duplicated(keep="last")]
            bars = bars.astype({c: float for c in _PRICE_COLUMNS})
            bars.loc[new.index, _PRICE_COLUMNS] = new
            bars.to_parquet(b_path + ".tmp", index=False)
            os.replace(b_path + ".tmp", b_path)
        move = fix[fix["fix"] == "date"]
        if len(move):
            actions.loc[move.index, "ex_date"] = move["shows_on"]
            actions.to_parquet(a_path + ".tmp", index=False)
            os.replace(a_path + ".tmp", a_path)
    return fix


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2013-01-01")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if not os.environ.get("EODHD_API_TOKEN"):
        sys.exit("EODHD_API_TOKEN not set")
    out = run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), EODHDAdapter(os.environ["EODHD_API_TOKEN"]), a.since, a.apply)
    print(out.sort_values("ex_date").to_string())
    print(out.groupby("fix")["rows"].agg(["size", "sum"]).to_string(), "| applied" if a.apply else "| nothing written")
