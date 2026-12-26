# scripts/precompute_practice_plans.py
"""Practice trades for the dip buys and the ETF pairs: log tonight's (once, only before they trade) and refresh every result.
Runs after the industry indexes are updated. No API calls, no orders.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_practice_plans.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
from barstore import practice_plans as Q                          # noqa: E402
from barstore.lab import fast_bars, trade_plans as T              # noqa: E402
from barstore.macro import relative as REL                        # noqa: E402
from barstore.macro.etfs import ETFS                              # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
from precompute_practice import next_session                      # noqa: E402
import run_trade_plan_study as study                              # noqa: E402


def picks(now: dt.datetime) -> tuple[list[str], dict[str, list[dict]], dict]:
    """(sessions up to the last stored one, today's picks by track, the home page's buys), by the functions the studies used."""
    w, spy = study.load((now.date() - dt.timedelta(days=800)).isoformat(), now.date().isoformat())
    days = list(spy.index)
    hit = (T.signals(w, T.eligible(w))[("leader dip", 1)] & study.gates(w, spy)[1]).iloc[-1]
    names = pd.read_parquet(os.path.join(study.DATA, "securities.parquet"), columns=["ticker", "name", "industry", "market_cap"]).drop_duplicates("ticker").set_index("ticker")
    dips = [{"buy": t, "buy_name": str(names["name"].get(t, t))} for t in hit.index[hit]]
    e = fast_bars.tables(study.DATA, ETFS, days[0], days[-1], days)
    pairs = REL.stretched(e["close"].ffill(limit=2), (e["raw_close"] * e["volume"]).tail(20).mean())
    path, reports = os.path.join(study.DATA, "earnings_upcoming.parquet"), {}
    if os.path.exists(path):
        u = pd.read_parquet(path, columns=["ticker", "report_date"]).astype(str)
        reports = u[u["report_date"] > days[-1]].groupby("ticker")["report_date"].min().to_dict()
    vs_200 = float(spy["close"].iloc[-1] / spy["close"].tail(200).mean() - 1)
    today = {"as_of": days[-1], "spy_vs_200": vs_200, "buys": Q.details([d["buy"] for d in dips], w, T.atr(w).iloc[-1], names, reports, days[-1])}
    return days, {"dips": dips, "pairs": pairs}, today


def run(data_dir: str, now: dt.datetime | None = None, picks=picks) -> list[dict]:
    now = now or dt.datetime.now(dt.timezone.utc)
    path = os.path.join(data_dir, "practice_plans_log.parquet")
    log = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame(columns=Q.COLUMNS)
    days, today, home = picks(now)
    new = log
    for track, p in today.items():
        new = Q.record(new, track, days[-1], p, days, now, next_session(days[-1]))
    if len(new) > len(log):
        new.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    rows: list[dict] = []
    if len(new):
        store, start, end = BarStore(data_dir), str(new["as_of"].min()), now.date().isoformat()
        spy = store.benchmark(start, end, as_of=end).drop_duplicates("date").set_index("date")
        bars = {}
        for t in {*new["buy"], *new["short"]} - {""}:
            h = store.history(t, start, end, as_of=end)
            if len(h):
                bars[t] = h.drop_duplicates("date").set_index("date")
        rows = Q.trades(new, bars, spy)
    dest = os.path.join(data_dir, "practice_plans.json")
    with open(dest + ".tmp", "w") as f:
        json.dump({"updated": now.isoformat(timespec="seconds"), "as_of": days[-1], "today": home, "trades": rows}, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"practice plans {days[-1]}: {len(new) - len(log)} added,", {k: Q.totals([r for r in rows if r["track"] == k]) for k in Q.TRACKS})
    return rows


if __name__ == "__main__":
    run(study.DATA)
