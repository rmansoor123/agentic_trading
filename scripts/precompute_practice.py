# scripts/precompute_practice.py
"""Practice trades: log tonight's list (once, only before it trades) and refresh every result.
Runs after precompute_focus.py. No API calls, no orders.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_practice.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import market_calendar, practice as P             # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def next_session(as_of: str) -> str:
    d = dt.date.fromisoformat(as_of) + dt.timedelta(days=1)
    while not market_calendar.is_trading_day(d):
        d += dt.timedelta(days=1)
    return d.isoformat()


def run(data_dir: str, now: dt.datetime | None = None) -> list[dict]:
    now = now or dt.datetime.now(dt.timezone.utc)
    path = os.path.join(data_dir, "practice_log.parquet")
    log = P.load(pd.read_parquet(path)) if os.path.exists(path) else pd.DataFrame(columns=P.COLUMNS)
    new = log
    for track, name in (("buys", "practice_buys.json"), ("strongest", "focus.json"), ("bigger", "practice_bigger.json")):
        src = os.path.join(data_dir, name)
        if os.path.exists(src):
            with open(src) as f:
                lst = json.load(f)
            if lst.get("as_of"):
                new = P.record(new, track, lst, now, next_session(lst["as_of"]))
    if len(new) > len(log):
        new.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    rows: list[dict] = []
    if len(new):
        store, start, end = BarStore(data_dir), str(new["as_of"].min()), now.date().isoformat()
        spy = store.benchmark(start, end, as_of=end).drop_duplicates("date").set_index("date")
        bars = {}
        for t in new["ticker"].unique():
            h = store.history(t, start, end, as_of=end)
            if len(h):
                bars[t] = h.drop_duplicates("date").set_index("date")
        rows = P.trades(new, bars, spy)
    dest = os.path.join(data_dir, "practice.json")
    with open(dest + ".tmp", "w") as f:
        json.dump({"updated": now.isoformat(timespec="seconds"), "trades": rows}, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"practice trades: {len(new) - len(log)} added, {P.totals(rows)}")
    return rows


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
