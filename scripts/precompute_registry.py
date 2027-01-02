# scripts/precompute_registry.py
"""The register of opportunities, every evening after the board. No API calls; it only reads what the other jobs left.
  data/opportunity/registry/        every opportunity and every strategy as they were that evening; written once, before the next open, or not at all
  data/opportunity/registry.json    the page: tonight's opportunities, the same by stock, twelve traders, the evidence of every strategy

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_registry.py
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import plan as PL                                                                                      # noqa: E402
from barstore.registry import contract as C, contribution as CO, evidence as E, options as OP, personas as PE, quality as Q, review as RV, shorts as SH, sources as SO, store as ST, together as TO, waves as WV   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# strategies a module writes: when it gave nothing tonight, its open opportunities are left as they are
HEADS = {"plan": ("plan.",), "system": ("system.",), "practice": ("practice.",), "morning": ("news.",), "strategies": ("rule.",), "intel": ("setup.", "forming."), "board": ("board.",), "predicted": ("list.",), "ideas": ("ideas.",)}


def build(data, day: str, stamp: str) -> dict:
    """Tonight's opportunities without ids."""
    ev = E.build(Path(data))
    leads, taken = SO.read(data, day)
    unknown = sorted({x["strategy"] for x in leads} - set(ev["strategies"]))
    for m, t in taken.items():
        if n := sum(x["module"] == m and x["strategy"] in unknown for x in leads):
            t["problem"] = f"{n} leads name a strategy the register does not know"
    leads = [x for x in leads if x["strategy"] not in unknown]
    k = SO.context(data, day, {t for x in leads for t in (x.get("legs") or [x["ticker"]])})
    mine = lambda x: E.unripe(ev["strategies"][x["strategy"]]) if x.get("exact") is False else ev["strategies"][x["strategy"]]      # a stock that does not meet the tested conditions tonight
    who = {(s, x.get("h")): PE.who(ev["strategies"][s], TO.family(s, ev["strategies"][s]["name"]), x.get("h") if x.get("h") is not None else ev["strategies"][s]["horizon"] if isinstance(ev["strategies"][s]["horizon"], int) else None) for x in leads for s in [x["strategy"]]}
    rec = [SO.record(x, day, stamp, {x["strategy"]: mine(x)}, k, who[(x["strategy"], x.get("h"))]) for x in leads]
    crowd = collections.Counter((r["market"]["sector"], r["classification"]["side"]) for r in rec)
    doubt = doubtful(data)
    for x, r in zip(leads, rec):
        s, c = r["market"]["sector"], r["classification"]["side"]
        r["risk"]["concentration"] = s and {"sector": s, "others_same_side": crowd[(s, c)] - 1, "limit": SH.LIM.sector}
        r["ranking"]["qualities"] = Q.look(r, mine(x), r["identity"]["ticker"] in doubt)
        r["ranking"]["version"] = Q.VERSION
    return {"evidence": ev, "records": rec, "every": [bool(x.get("every")) for x in leads], "taken": taken, "unknown": unknown, "context": k}


def doubtful(data) -> set[str]:
    """Stocks whose prices of the last three months the data check does not trust."""
    p = Path(data, "opportunity/journal.json")
    try:
        d = json.loads(p.read_text())
        return {r["ticker"] for r in d.get("rows", []) for w in r.get("limits") or [] if "doubt" in str(w).lower() or "trusted" in str(w).lower()}
    except (OSError, ValueError):
        return set()


def main(data_dir: str, now: dt.datetime | None = None) -> dict | None:
    from precompute_plan import in_time
    t0, now = time.time(), now or dt.datetime.now(dt.timezone.utc)
    data = Path(data_dir)
    spy = pd.read_parquet(data / "bars.parquet", columns=["date"], filters=[("ticker", "==", "SPY")])["date"].astype(str)
    day, stamp = spy.max(), now.isoformat(timespec="seconds")
    target = PL.sessions_after(day, 1)
    b = build(data, day, stamp)
    if not b["records"]:
        print(f"nothing of {day} to register")
        return None
    ok, written = in_time(day, now, target), [x["as_of"] for x in ST.written(data)]
    _, ev = ST.load(data)
    past = ST.now(ev[ev["as_of"] < day] if ev is not None else None)
    good = tuple(h for m, t in b["taken"].items() if t["leads"] and not t["problem"] for h in HEADS[m])
    last = {t: f["last_price"] for t, f in b["context"]["facts"].items() if f.get("last_price")}
    old = [x["ticker"].split("/")[0] for x in past.values() if x["state"] not in C.OVER and x["ticker"].split("/")[0] not in last]
    last |= {t: f["last_price"] for t, f in SH.facts(data, old, day).items() if f.get("last_price")} if old else {}
    rec, events, twice = ST.join(b["records"], b["every"], past, day, {x["strategy"] for x in past.values() if x["strategy"].startswith(good)}, last)
    if wrong := [(r["identity"]["id"], f) for r in rec for f in C.faults(r)]:
        raise ValueError(f"{len(wrong)} records are not whole, for example {wrong[:3]}")
    at = now + dt.timedelta(seconds=time.time() - t0)                                                                # the work took time: the clock is read again at the writing
    ok = ok and in_time(day, at + dt.timedelta(minutes=1), target)
    if day not in written and ok:
        stamp = at.isoformat(timespec="seconds")
        for r in rec:
            r["time"]["recorded_at"] = stamp
        ST.write(data, day, ST.tables(rec, events, b["evidence"]), {"recorded_at": stamp, "for": target, "version": C.VERSION, "count": len(rec), "modules": {m: t["leads"] for m, t in b["taken"].items()}}, stamp)
        written.append(day)
    elif day in written:                                                                                             # what was written before the open is what the page shows
        kept = ST.load(data)[0]
        rec = [json.loads(x) for x in kept.loc[kept["as_of"] == day, "record"]]
    try:
        review = RV.page(data, day)
    except Exception as e:                                                                                           # noqa: BLE001: a look back must not take tonight's page away
        review = {"problem": f"{type(e).__name__}: {e}"}
        print(f"  the look back failed: {review['problem']}")
    try:
        given = carried(data, day)
    except Exception as e:                                                                                           # noqa: BLE001: the same
        given = {"problem": f"{type(e).__name__}: {e}"}
        print(f"  size and strength in the index failed: {given['problem']}")
    names = {k: s["name"] for k, s in b["evidence"]["strategies"].items()}
    stocks = TO.by_stock(rec, SO.passed(data, day), SO.mentions(data, day), names)
    shorts = [{"ticker": r["identity"]["ticker"], "borrow": r["feasibility"]["borrow"]} for r in rec if r["classification"]["side"] == "short"]
    desk = json.loads((data / "opportunity/board.json").read_text()) if (data / "opportunity/board.json").exists() else {}
    fills, held = paper(data, desk)
    life = ST.now(ST.load(data)[1])
    page = {"as_of": day, "for": target, "generated_at": stamp, "recorded": day in written, "recorded_at": next((x["recorded_at"] for x in ST.written(data) if x["as_of"] == day), None), "evenings": len(written), "missed": ST.missed(data, day), "modules": b["taken"], "unknown": b["unknown"], "twice": twice,
            "contribution": given, "records": rec, "stocks": stocks, "summary": TO.summary(stocks), "traders": PE.lists(rec), "order": Q.ORDER_WORDS, "qualities": Q.NAMES, "evidence": b["evidence"], "changes": ST.changed(data), "states": dict(collections.Counter(x["state"] for x in life.values())), "shorts": SH.counts(shorts, fills, held) | {"limits": {"stock": SH.LIM.short, "sector": SH.LIM.sector, "dollars": SH.LIM.dollars}, "no_limit": SH.NO_LIMIT, "basis": SH.BASIS}, "waves": WV.page(), "options": OP.coverage(data), "review": review, "faults": ST.faults(data)}
    p = data / "opportunity/registry.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean(page), default=str, allow_nan=False))
    os.replace(tmp, p)
    print(f"register {day}: {len(rec)} opportunities in {len(stocks)} stocks, {len(events)} changes, {'written' if page['recorded'] else 'NOT written, the open had passed'}, {time.time() - t0:.0f} s")
    for m, t in b["taken"].items():
        if t["problem"]:
            print(f"  {m}: {t['problem']}")
    return page


def carried(data: Path, day: str) -> dict:
    """Size against strength in the S&P 500 fund."""
    from barstore.lab import fast_bars
    h = pd.read_parquet(data / "market_map/spy_holdings.parquet").drop_duplicates("ticker").set_index("ticker")
    days = sorted(pd.read_parquet(data / "bars.parquet", columns=["date"], filters=[("ticker", "==", "SPY"), ("date", "<=", day)])["date"].astype(str))[-CO.SPAN - 1:]
    c = fast_bars.tables(str(data), list(h.index), days[0], day, days, true_dividends=True)["close"].ffill(limit=3)
    return CO.page(CO.table(c, h["weight"].astype(float)), h["name"].to_dict(), day, days[0])


def paper(data, board: dict) -> tuple[int | None, int | None]:
    """(shorts filled so far in the followed simulated trades of the board, short positions the simulated accounts hold now). Accounts rebuilt afterwards are not counted."""
    from barstore.trade import commit, shadow
    rows = [r for r in (board.get("paper") or {}).get("rows", []) if r["side"] == "short"]
    st = commit.read(Path(data, "opportunity/board/paper/shadow"), "state")
    held = None
    if st is not None:
        st = st[(st["as_of"] == st["as_of"].max()) & ~st["account"].str.endswith(shadow.REBUILT)]
        held = int((st["part"].eq(-1) & (st["value"] < 0) & ~st["ticker"].isin(["SPY", ""])).sum())
    return sum(int(r["opened"]) for r in rows) if board.get("paper") else None, held


def clean(x):
    import numpy as np
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [clean(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    return int(x) if isinstance(x, np.integer) else bool(x) if isinstance(x, np.bool_) else x


if __name__ == "__main__":
    main(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
