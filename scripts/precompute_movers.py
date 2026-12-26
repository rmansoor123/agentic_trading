# scripts/precompute_movers.py
"""Write data/movers.json: the last session's big moves, the headline behind each, and what moves
like it did next (data/lab/runs/*_overreaction.json). 5 API calls a stock, at most MAX_NAMES.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_movers.py
"""
from __future__ import annotations

import glob
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import movers as M, sessions, watchlist as W       # noqa: E402
from barstore import news_store                                   # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                 # noqa: E402
from precompute_focus import _TAIL                               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_NAMES = 120


def run(data_dir: str, adapter=None) -> dict:
    def read(name, **kw):
        return pd.read_parquet(os.path.join(data_dir, name), **kw)
    secs = read("securities.parquet").drop_duplicates("ticker").set_index("ticker")
    since = (pd.Timestamp.today() - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    b = read("bars.parquet", columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", since)])
    cov = sessions.session_coverage(b)
    b = b[b["date"].isin(cov[cov >= sessions.MIN_COVERAGE].index) & b["ticker"].isin(secs.index[secs["type"] == "common"])]
    b["dv"] = b["close"] * b["volume"]
    raw, dv = (b.pivot(index="date", columns="ticker", values=k) for k in ("close", "dv"))
    actions = read("corporate_actions.parquet")
    close = W.split_adjusted(raw, actions[actions["type"] == "split"])
    day, before = str(raw.index[-1]), str(raw.index[-2])
    m = M.big_moves(close, raw, dv, secs["market_cap"])
    m = m.head(MAX_NAMES)
    rep = M.earnings_sessions(read("earnings.parquet", filters=[("report_date", ">=", since)]), list(raw.index))
    runs = sorted(glob.glob(os.path.join(data_dir, "lab", "runs", "*_overreaction.json")))
    study = {}
    if runs:
        with open(runs[-1]) as f:
            study = json.load(f)

    def one(r):
        t = r["ticker"]
        name = _TAIL.sub("", secs["name"].get(t) or t).strip(" ,-")
        arts, failed = [], adapter is None
        if adapter:
            try:
                arts = [a for a in adapter.fetch_news(t, before, 60) if a["date"] >= f"{before}T20:00"]
            except Exception as e:                       # noqa: BLE001 — the move is still worth showing
                print(f"no news for {t}: {type(e).__name__}")
                failed = True
        why, head = M.reason(arts, t, name, (t, day) in rep)
        known = not failed or why == "earnings"
        if M.unconfirmed(r["ret"], why):
            return {**r, "name": name, "sector": secs["sector"].get(t) or None, "reason": None, "headline": None,
                    "label": "Price unconfirmed: extreme move with no story", "evidence": None}
        return {**r, "name": name, "sector": secs["sector"].get(t) or None, "reason": why if known else None,
                "label": M.LABELS[why] if known else "News feed unavailable", "headline": head,
                "evidence": M.evidence(study, r["ret"], why, (t, day) in rep) if known else None}
    with ThreadPoolExecutor(3) as ex:
        rows = list(ex.map(one, m.to_dict("records")))
    out = {"as_of": day, "min_move": M.MIN_MOVE, "moves": rows, "summary": M.summary(study)}
    dest = os.path.join(data_dir, "movers.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"movers {day}: {len(rows)} moves; reasons {pd.Series([r['label'] for r in rows]).value_counts().to_dict()}")
    return out


if __name__ == "__main__":
    token = os.environ.get("EODHD_API_TOKEN", "")
    data = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    adapter = EODHDAdapter(token) if token else None
    if adapter:
        adapter.news_sink = news_store.stock_sink(data)
    run(data, adapter)
