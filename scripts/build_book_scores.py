"""The Daily Book's score of every stock and day since 2014, companies now gone included, with the signals chosen in December 2026. No calls, nothing is fitted.
  .venv/bin/python scripts/build_book_scores.py data/testset data/book/runs OUT.parquet"""
import json
import os
import sys
import time
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore import sessions  # noqa: E402
from barstore.book import live as L  # noqa: E402
from barstore.book.composite import composite  # noqa: E402
from barstore.book.inputs import FLOW, IND, attach  # noqa: E402
from barstore.lab.event_signals import load_event_tables  # noqa: E402
from barstore.lab.leader_signals import LEADER_COLUMNS, load_leader_context  # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars, load_benchmark  # noqa: E402
from barstore.store.barstore import BarStore  # noqa: E402

BASE, t0 = "2026-12-18", time.time()
src, runs, out = sys.argv[1:4]
label = L.UNIVERSES["all"][0]
cands = L.candidates(pd.read_parquet(os.path.join(runs, f"{BASE}_selection.parquet")), json.loads(Path(runs, f"{BASE}_chosen.json").read_text())[label], label)
columns = sorted({c.column for c in cands} - {FLOW.column, IND.column} | {"beta"})
store = BarStore(src)
cov = sessions.session_coverage(store._read_table("bars"))
days = [d for d in sorted(cov[cov >= sessions.MIN_COVERAGE].index) if d >= "2012-10-01"]
secs = store._read_table("securities")
common = set(secs.loc[secs["type"] == "common", "ticker"])
tickers = sorted(t for t in store._ensure_bars_index() if t in common)
print(len(tickers), "stocks", days[0], days[-1], columns, flush=True)
bars, bench = load_adjusted_bars(store, tickers, days[0], days[-1], sessions=set(days)), load_benchmark(store, days[0], days[-1], sessions=set(days))
print("bars", round(time.time() - t0), "s", flush=True)
leaders = load_leader_context(src, secs) if any(c in LEADER_COLUMNS for c in columns) else None
p = build_lab_panel(bars, bench, columns, horizons=(1,), keep_from="2013-12-15", events=load_event_tables(src), leaders=leaders)
p = attach(p, bars, secs, src)
print("panel", len(p), round(time.time() - t0), "s", flush=True)
p["score"] = composite(p, cands + [IND])["score"].astype("float32")
p[["date", "ticker", "sector", "beta", "score"]].to_parquet(out, index=False)
print("done", p["score"].notna().sum(), "scores", round(time.time() - t0), "s")
