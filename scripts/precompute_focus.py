# scripts/precompute_focus.py
"""Write data/focus.json for the home page: the one list and its record (barstore.focus).

Runs after the ledger (scripts/pipeline.sh), which journals tonight's leads. No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_focus.py
"""
from __future__ import annotations

import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import focus                                       # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TAIL = re.compile(r"\s*-?\s*(class [a-z]|common (stock|shares?)|ordinary shares?|american depositary).*$|\s+c$", re.I)


def run(data_dir: str) -> dict:
    def read(name, **kw):
        return pd.read_parquet(os.path.join(data_dir, name), **kw)
    playbook, journal = read("playbook.parquet"), read("lead_journal.parquet")
    tickers = sorted({*focus.pick(playbook)["ticker"], *focus.pick(journal)["ticker"]})
    end = str(playbook["as_of"].astype(str).max())
    start = (pd.Timestamp(min(focus.pick(journal)["as_of"].min(), end)) - pd.Timedelta(days=75)).strftime("%Y-%m-%d")
    store = BarStore(data_dir)
    spy = store.benchmark(start, end, as_of=end).set_index("date")
    o, c = {"SPY": spy["open"]}, {"SPY": spy["close"]}
    for t in tickers:
        h = store.history(t, start, end, as_of=end).drop_duplicates("date").set_index("date")
        if len(h):
            o[t], c[t] = h["open"], h["close"]
    opens, closes = (pd.DataFrame(x).reindex(spy.index) for x in (o, c))
    secs = store._read_table("securities").drop_duplicates("ticker").set_index("ticker")["name"].fillna("")
    path = os.path.join(data_dir, "earnings_upcoming.parquet")
    upcoming = {}
    if os.path.exists(path):
        u = pd.read_parquet(path, columns=["ticker", "report_date"])
        u = u[u["report_date"] > end].sort_values("report_date").drop_duplicates("ticker")
        upcoming = dict(zip(u["ticker"], u["report_date"]))
    out = focus.build(playbook, journal, opens, closes,
                      {t: _TAIL.sub("", secs.get(t, "")).strip(" ,-") for t in tickers}, upcoming)
    dest = os.path.join(data_dir, "focus.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"focus list {out['as_of']}: {len(out['leads'])} names; record {out['record']}")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
