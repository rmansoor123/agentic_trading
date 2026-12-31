# scripts/precompute_journal.py
"""The lead journal, every evening after the strategies job. No API calls.
  data/opportunity/daily/DAY.parquet   what is known tonight about every stock that can be traded; written once, never again
  data/opportunity/journal.parquet     every lead, written down before it can trade; rows are only added
  data/opportunity/considered.parquet  everybody the lists and strategies looked at, taken or not, and why not; rows are only added
  data/opportunity/journal.json        the page: today's leads, the record of all earlier ones

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_journal.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import focus, plan as P, practice_plans                                  # noqa: E402
from barstore.lab import doubts                                                        # noqa: E402
from barstore.opportunity import features as F, journal as J, store as DB              # noqa: E402
from barstore.store.barstore import BarStore                                           # noqa: E402
from barstore.system import leads as L                                                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECENT = 63                                            # sessions back in which a doubtful price day is worth a warning


def read(path: str, columns: list[str] = ()) -> pd.DataFrame:
    return pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame(columns=list(columns))


def clean(x):
    """Numbers fit for JSON."""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return round(float(x), 5) if np.isfinite(x) else None
    return int(x) if isinstance(x, np.integer) else None if x is pd.NA else x


def evening(data_dir: str, root: str, day: str):
    """(what was known about every stock at the close of `day`, the tables cut off at that day). Nothing dated later is loaded: prices, filings, reports, short interest, insiders, news and macro series all
    end there, and the check below stops the run if one row is of another day. The table is written once and never again."""
    from barstore.system.detectors import Data
    path = os.path.join(root, "daily", f"{day}.parquet")
    start = (pd.Timestamp(day) - pd.DateOffset(years=3)).strftime("%Y-%m-%d")
    if pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["date"], filters=[("ticker", "==", "SPY"), ("date", "==", day)]).empty:
        raise RuntimeError(f"no prices for {day}")
    D = Data(data_dir, start=start, end=day)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        x, _, _ = F.table(D, first=day)
        x.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    x = pd.read_parquet(path)
    if set(x["date"]) != {day} or x["ticker"].duplicated().any():
        raise RuntimeError(f"{path} holds other days than {day}, or a stock twice")
    return x.set_index("ticker"), D


def everybody(data_dir: str, as_of: str) -> list[dict]:
    """The stocks the daily lists looked at tonight."""
    def js(name):
        try:
            with open(os.path.join(data_dir, name)) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}
    book = read(os.path.join(data_dir, "book", "journal.parquet"), ["as_of", "side", "universe", "variant", "ticker", "score"])
    book = book[(book["universe"] == "all") & (book["variant"] == "industry_sector_neutral")]
    p = read(os.path.join(data_dir, "playbook.parquet"), ["as_of", "source", "bucket", "side", "ticker", "strength"])
    p = p[(p["source"] == focus.SOURCE) & (p["bucket"] == focus.BUCKET) & (p["side"] == focus.SIDE)].sort_values(["strength", "ticker"], ascending=[False, True]).drop_duplicates("ticker")
    return J.considered(js("plan.json"), book, js("practice_bigger.json"), p, js("system.json"), js("movers.json"), js("practice_plans.json").get("today") or {}, as_of, focus.HOLD, practice_plans.HOLD, L.HOLD)


def known(row: pd.Series | None) -> dict:
    return {} if row is None else {k: clean(row[k]) for k in J.SHOWN if k in row.index}


def run(data_dir: str, now: dt.datetime | None = None) -> dict:
    warnings.filterwarnings("ignore")
    from precompute_plan import in_time
    t0, now, root = time.time(), now or dt.datetime.now(dt.timezone.utc), os.path.join(data_dir, "opportunity")
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(data_dir, "strategy_signals.json")) as f:
        signals = json.load(f)
    from barstore.system import rulebook
    as_of, path = signals["as_of"], os.path.join(root, "journal.parquet")
    now_f, D = evening(data_dir, root, as_of)
    z = doubts.find(D, data_dir)
    doubt = z[z["doubt"] & (z["date"] >= D.I[-RECENT])].groupby("ticker")["date"].max().to_dict()
    old = read(path) if os.path.exists(path) else None
    log = lambda n: read(os.path.join(data_dir, n), ["as_of", "side", "track", "ticker", "name", "source", "buy", "buy_name", "recorded_at"])
    new = J.listed(log("plan_log.parquet"), log("system_log.parquet"), log("practice_log.parquet"), log("practice_plans_log.parquet"), focus.HOLD, practice_plans.HOLD, L.HOLD)
    picks, rules, pool = J.candidates(signals, rulebook.RESULTS)
    if in_time(as_of, now, P.sessions_after(as_of, 1)):                                # a lead written after its open would be hindsight
        new += picks
        J_pool = pool + everybody(data_dir, as_of)
    else:
        J_pool = []
    have = set() if old is None else set(map(tuple, old[["as_of", "side", "ticker", "source"]].to_numpy()))
    new = [x for x in new if (x["as_of"], x["side"], x["ticker"], x["source"]) not in have]
    reports = read(os.path.join(data_dir, "earnings_upcoming.parquet"), ["ticker", "report_date"])
    reports = reports[reports["report_date"].astype(str) > as_of].sort_values("report_date").drop_duplicates("ticker").set_index("ticker")["report_date"].astype(str).str[:10].to_dict()
    past = {d: evening(data_dir, root, d)[0] for d in sorted({x["as_of"] for x in new} - {as_of})}                    # a list that was written while this job did not run
    first = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "first_date"]).drop_duplicates("ticker").set_index("ticker")["first_date"].astype(str)
    sids = {t: DB.sid(t, d) for t, d in first.items()}
    for x in new:                                                                      # what was known that evening
        t = now_f if x["as_of"] == as_of else past.get(x["as_of"])
        f = known(t.loc[x["ticker"]]) if t is not None and x["ticker"] in t.index else {}
        x["sid"], x["known_at"] = sids.get(x["ticker"]), "that evening" if x["as_of"] == as_of and in_time(as_of, now, P.sessions_after(as_of, 1)) else "worked out later from data cut off that evening"
        x["known"], x["dollars"] = f, x.get("dollars") or f.get("dollars")
        x["close"] = x.get("close") or (float(t.loc[x["ticker"], "price"]) if f else None)
        x["industry"] = x.get("industry") or (t.loc[x["ticker"], "industry"] if f else None) or None
        extra = {k: float(t.loc[x["ticker"], k]) for k in ("listed", "si", "atr")} if f else {}
        same = x["as_of"] == as_of
        x["limits"] = x["limits"] + J.about_stock(x["side"], extra, reports.get(x["ticker"]) if same else None, x["exit_date"], doubt.get(x["ticker"]) if same else None)
        if not f:
            x["limits"].append("Under $5, $20M a day or three months of trading, so it is outside what our tests cover.")
    book = J.write(old, new, now.isoformat(timespec="seconds"))
    book.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)
    pp = os.path.join(root, "considered.parquet")
    everyone = J.write_pool(read(pp) if os.path.exists(pp) else None, J_pool, sids, now.isoformat(timespec="seconds"))
    if len(everyone):
        everyone.to_parquet(pp + ".tmp", index=False)
        os.replace(pp + ".tmp", pp)
    start, prices = str(book["as_of"].min()) if len(book) else as_of, BarStore(data_dir)
    one = lambda b: b.drop_duplicates("date").set_index("date")
    spy = one(prices.benchmark(start, as_of, as_of=as_of))
    bars = {t: one(prices.history(t, start, as_of, as_of=as_of)) for t in book.loc[book["kind"].eq("list"), "ticker"].unique()}
    names = set(book.loc[book["kind"].eq("candidate"), "ticker"])
    trades = pd.read_parquet(os.path.join(data_dir, "strategy_trades.parquet"), filters=[("ticker", "in", sorted(names))]) if names else pd.DataFrame()
    rows = [{**r, "limits": json.loads(r["limits"]) or [], "known": json.loads(r["known"]) or {}, **x, "exit_date": x["exit_date"] or r["exit_date"]} for r, x in zip(book.to_dict("records"), J.results(book, bars, spy, trades))]
    rows = sorted(rows, key=lambda r: (r["as_of"], r["kind"] == "candidate", r["dollars"] or 0), reverse=True)
    out = clean({"as_of": as_of, "trade_date": P.sessions_after(as_of, 1), "updated": now.isoformat(timespec="seconds"), "rules": rules, "rows": rows, "summary": J.summary(rows) if rows else [], "stocks": len(now_f), "quality": J.quality(everyone, D), "quality_since": str(everyone["as_of"].min()) if len(everyone) else None, "passed_over": everyone[(everyone["as_of"] == as_of) & ~everyone["taken"].astype(bool)][["ticker", "side", "source", "rank", "why"]].to_dict("records") if len(everyone) else [],
                 "labels": {k: list(F.WHAT[k]) for k in J.SHOWN}})
    with open(os.path.join(root, "journal.json.tmp"), "w") as f:
        json.dump(out, f, allow_nan=False, separators=(",", ":"))
    os.replace(os.path.join(root, "journal.json.tmp"), os.path.join(root, "journal.json"))
    today = [r for r in rows if r["as_of"] == as_of]
    print(f"journal {as_of}: {len(now_f)} stocks described, {len(new)} leads added, {len(book)} in all; tonight {sum(r['side'] == 'buy' for r in today)} buys, {sum(r['side'] == 'short' for r in today)} shorts, "
          f"{sum(r['kind'] == 'candidate' for r in today)} candidates; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
