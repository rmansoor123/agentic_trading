"""Phase 3, every evening after the lead journal. No API calls.
  data/opportunity/intel.json                the page: market, sectors, industries, stocks in formation, ranked opportunities with plan and evidence, the record so far
  data/opportunity/opportunities.parquet     the forward journal: every stock with a setup, shown or not and why; rows are only added
  data/opportunity/plans.parquet             the trade each would be, frozen that evening
  data/opportunity/evenings.jsonl            one line an evening, also without setups: what was looked at and the fingerprints of code, rules and prices
  data/opportunity/outcomes.parquet          the first known result of each finished trade

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_intel.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import market_calendar, news_reason, news_store, plan as P              # noqa: E402
from barstore.intel import answers as A, forward, lifecycle as W, matrix as X, setups as S, tonight as N          # noqa: E402
from barstore.lab import doubts, execution as EX                                          # noqa: E402
from barstore.opportunity import features as F, store as DB                           # noqa: E402
from precompute_journal import RECENT, clean, evening, read                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEWS_DAYS = 5


def sessions_between(a: str, b: str) -> int:
    d, n, end = dt.date.fromisoformat(a), 0, dt.date.fromisoformat(b)
    while d < end:
        d += dt.timedelta(days=1)
        n += market_calendar.is_trading_day(d)
    return n


def named(signals: dict, grades: dict) -> dict[str, list[dict]]:
    """ticker -> the strategies that name it tonight or still hold it."""
    out: dict[str, list[dict]] = {}
    for r in signals.get("rules", []):
        for x in r["now"]:
            out.setdefault(x["t"], []).append({"n": r["n"], "side": r["side"], "name": r["name"], "grade": grades.get((r["n"], r["side"]), "few"), "new": bool(x["new"])})
    return out


GUIDANCE = re.compile(r"guidance|outlook|forecast|raises? (?:its |full|fy|20)|cuts? (?:its |full|fy|20)|(?:sees|expects) (?:q[1-4]|fy|full)", re.I)


def story(title: str) -> str:
    return "Guidance" if GUIDANCE.search(title) else next((news_reason.LABELS[k] for k, rx in news_reason._RULES if rx.search(title)), "Other story")


def catalysts(ticker: str, name: str, f: dict, sessions: list[str], upcoming: dict, news: pd.DataFrame) -> list[dict]:
    """What is known, each with when it became known. Nothing without a time is used."""
    out = []
    if ticker in upcoming:
        u = upcoming[ticker]
        out.append({"kind": "Next report", "at": u["date"], "text": f"Reports earnings {'before the open' if u['timing'] == 'before' else 'after the close' if u['timing'] == 'after' else '(time not known)'}"})
    age, move = f.get("e_age"), f.get("e_move")
    if age is not None and np.isfinite(age) and age <= 63:
        beat = f.get("e_beat")
        out.append({"kind": "Last report", "at": sessions[-1 - int(age)], "text": f"Reported {int(age)} sessions ago" + ("" if beat is None or not np.isfinite(beat) or beat == 0 else ", beat the estimate" if beat > 0 else ", missed the estimate")
                    + (f", the stock moved {move:+.1%}" if move is not None and np.isfinite(move) else "")})
    if f.get("ins_buy") and np.isfinite(f["ins_buy"]) and f["ins_buy"] >= 2:
        out.append({"kind": "Insiders", "at": sessions[-1], "text": f"{int(f['ins_buy'])} insiders bought in the 21 sessions to this day, by the filings"})
    mine = [r for r in news.to_dict("records") if news_reason.about(r["title"], ticker, name or ticker) and not news_reason.ADVERT.search(r["title"])]
    for r in mine[:3]:
        out.append({"kind": story(r["title"]), "at": r["at"], "seen": r["seen_at"], "text": r["title"], "link": r["link"], "source": r["source"]})
    return out


def run(data_dir: str, now: dt.datetime | None = None) -> dict:
    warnings.filterwarnings("ignore")
    from precompute_plan import in_time
    t0, now, root = time.time(), now or dt.datetime.now(dt.timezone.utc), os.path.join(data_dir, "opportunity")
    with open(os.path.join(data_dir, "strategy_signals.json")) as f:
        signals = json.load(f)
    as_of, weights, res = signals["as_of"], N.shipped("weights.json"), N.shipped("results.json")
    day, D = evening(data_dir, root, as_of)
    day = day[day.index.isin(D.pos)]
    ok = F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy()
    base = W.base(D.c, D.spy)
    waves = {k: W.category(k, D.c, D.v, base) for k in W.CATEGORIES}
    mk, industries, sectors = N.market(D, ok, res), N.groups(D, ok, D.ind), N.groups(D, ok, D.ind_sector)
    gone = {g["name"]: g["state"] for g in industries}
    up = read(os.path.join(data_dir, "earnings_upcoming.parquet"), ["ticker", "report_date", "timing"])
    up = up[up["report_date"].astype(str).str[:10] > as_of].sort_values("report_date").drop_duplicates("ticker")
    upcoming = {r["ticker"]: {"date": str(r["report_date"])[:10], "timing": r["timing"]} for r in up.to_dict("records")}
    far = {d: sessions_between(as_of, d) for d in {x["date"] for x in upcoming.values()} if d <= (pd.Timestamp(as_of) + pd.Timedelta(days=190)).strftime("%Y-%m-%d")}
    z = doubts.find(D, data_dir)
    doubt = set(z.loc[z["doubt"] & (z["date"] >= D.I[-RECENT]), "ticker"])
    q = N.choose(N.opportunities(D, day, weights, res, base, waves), {t: far.get(x["date"]) for t, x in upcoming.items()}, doubt)
    from barstore.system import rulebook
    who = named(signals, {(r["n"], r["side"]): r["grade"] for r in rulebook.RESULTS["rows"]})
    q["agree"] = [[x for x in who.get(t, []) if x["side"] == s] for t, s in zip(q["ticker"], q["side"])]
    q["differ"] = [[x for x in who.get(t, []) if x["side"] != s] for t, s in zip(q["ticker"], q["side"])]
    sec = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "industry", "first_date"]).drop_duplicates("ticker").set_index("ticker")
    news = news_store.load(data_dir, since=(pd.Timestamp(as_of) - pd.Timedelta(days=NEWS_DAYS)).strftime("%Y-%m-%d"))
    by: dict[str, list[int]] = {}
    for i, tags in enumerate(news["tags"]):
        for t in tags:
            if t.startswith("stock:"):
                by.setdefault(t[6:], []).append(i)
    past = {(r["category"], r["kind"], "buy" if r["side"] > 0 else "short"): r for r in res["setups"]}
    cost, rows = dict(zip(day.index, EX.one_way(day["dollars"], day["vol_21"]))), []
    rate, rate_hard = (dict(zip(day.index, f(day["si"], day["dollars"]))) for f in (EX.borrow_rate, EX.borrow_hard))
    had_ = {t: EX.WORDS[k] for t, k in zip(day.index, EX.availability(day["si"], day["dollars"]))}
    prices = {t: float(x) for t, x in zip(D.cols, D.raw.iloc[-1])}
    plans = [N.plan(1 if r.side == "buy" else -1, r.kind, r.category, prices[r.ticker], prices[r.ticker] * r.level / r.close, r.swing, cost[r.ticker], (past.get((r.category, r.kind, r.side), {}).get("exits") or {}).get(S.MAIN.get(r.kind, "stop")), rate[r.ticker])
             for r in q.itertuples()]
    # six separate answers for every stock, as places of the day; for the shown ones also what followed in the past
    now_ = day.assign(**{f"{k}_up_size": waves[k][1]["size"][-1, [D.pos[t] for t in day.index]] for k in W.CATEGORIES})
    learned, cells = A.shipped(), {(c["rule"], c["axis"], c["value"]): c for c in N.shipped("matrix.json").get("cells", [])}
    places = A.tonight(now_, learned) if learned else None
    q["answers"] = [json.dumps({k: round(float(places.at[t, f"{k}_{S.HOLD[c]}"]), 2) for k in A.QUESTIONS}) if places is not None else "" for t, c in zip(q["ticker"], q["category"])]
    state_now = X.tonight(day.assign(ticker=day.index).drop(columns="ticker"), {g["name"]: g["state"] for g in sectors}, mk["state"]) if cells else None
    simple = X.simple(q, day)
    past_cases = os.path.join(root, "alike.parquet")
    like = A.similar(now_, sorted(set(q.loc[q["shown"], "ticker"])), pd.read_parquet(past_cases)) if os.path.exists(past_cases) else {}
    fact = [c for c in A.USED if c in day.columns]
    q["trigger"], q["valid"], q["hold"] = [p["trigger"] for p in plans], [p["valid"] for p in plans], [p["hold"] for p in plans]
    q["use_stop"], q["borrow"], q["cost"], q["persona"] = [S.MAIN.get(k) != "time" for k in q["kind"]], q["ticker"].map(rate).astype(float), q["ticker"].map(cost).astype(float), q["category"].map(S.PERSONA)
    q["borrow_hard"], q["available"] = q["ticker"].map(rate_hard).astype(float), np.where(q["side"].eq("short"), q["ticker"].map(had_), "")
    q["facts"] = [json.dumps({k: round(float(v), 6) for k, v in day.loc[t, fact].items() if pd.notna(v)}) for t in q["ticker"]]
    q["stop_x"], q["level_x"] = [p["stop"] / prices[t] for p, t in zip(plans, q["ticker"])], q["level"] / q["close"]
    for i, (r, p) in enumerate(zip(q.to_dict("records"), plans)):
        if not r["shown"]:
            continue
        f = day.loc[r["ticker"]].to_dict()
        ind = sec["industry"].get(r["ticker"])
        mine = news.iloc[by.get(r["ticker"], [])].sort_values("at", ascending=False)
        side, rule = 1 if r["side"] == "buy" else -1, f"{r['category']} {r['kind']} {r['side']}"
        more = {"answers": A.expect(places.loc[r["ticker"]], side, S.HOLD[r["category"]], learned) if places is not None else None, "alike": like.get(r["ticker"]), "simple": {k: int(v) for k, v in simple.iloc[i].items() if pd.notna(v)},
                "money": X.money(rule, cells), "conditions": X.evidence(rule, state_now.loc[r["ticker"]], cells) if state_now is not None else [], "stage": N.stage(waves[r["category"]], 1 if r["wave"] > 0 else -1, D.pos[r["ticker"]])}
        yes, no = N.reasons(r, f, ind, r["agree"], r["differ"], gone)
        rows.append({k: r[k] for k in ("ticker", "category", "kind", "side", "grade", *S.SCORES, "rank", "place", "of", "signs", "agree", "differ")} | {"name": sec["name"].get(r["ticker"]), "industry": ind, "close": prices[r["ticker"]],
                    "dollars": f["dollars"], "persona": S.PERSONA[r["category"]], "plan": p | ({"borrow": rate[r["ticker"]], "borrow_hard": rate_hard[r["ticker"]], "available": had_[r["ticker"]]} if r["side"] == "short" else {}), "for": yes, "against": no, **more, "catalysts": catalysts(r["ticker"], sec["name"].get(r["ticker"]), f, list(D.I), upcoming, mine)})
    order = {"supported": 0, "open": 1}
    rows.sort(key=lambda r: (order[r["grade"]], bool(r["money"]) and r["money"]["label"] == "negative", -r["rank"]))
    form = N.forming(D, day, weights, waves)
    for r in form:
        x = prices[r["ticker"]] / r["close"]
        r |= {"level": r["level"] * x, "close": prices[r["ticker"]], "name": sec["name"].get(r["ticker"]), "industry": sec["industry"].get(r["ticker"]), "report": upcoming.get(r["ticker"], {}).get("date")}
    book_path = os.path.join(root, "opportunities.parquet")
    old = read(book_path) if os.path.exists(book_path) else None
    late = not in_time(as_of, now, P.sessions_after(as_of, 1))
    first = sec["first_date"].astype(str).to_dict()
    new = q.assign(as_of=as_of, sid=[DB.sid(t, first[t]) for t in q["ticker"]], industry=q["ticker"].map(sec["industry"]), market=mk["state"], agree=q["agree"].map(len), differ=q["differ"].map(len))
    stamp, paths = now.isoformat(timespec="seconds"), {k: os.path.join(root, f"{k}.parquet") for k in ("plans", "outcomes")}
    had = {k: read(p) if os.path.exists(p) else None for k, p in paths.items()}
    book = forward.write(old, new.iloc[:0] if late else new, stamp)
    again = old is not None and as_of in set(old["as_of"])                                       # an evening that is already written gets no plan afterwards
    plan_book = forward.write(had["plans"], new.iloc[:0] if late or again else new, stamp, forward.PLAN)
    lines = Path(root, "evenings.jsonl")
    if not again:
        forward.note(lines, {"as_of": as_of, "stocks": int(ok[-1].sum()), "setups": len(q), "shown": int(q["shown"].sum()), "buys": int((q["shown"] & q["side"].eq("buy")).sum()),
                             "shorts": int((q["shown"] & q["side"].eq("short")).sum()),
                             "left": {k: int(v) for k, v in q[~q["shown"]].groupby("why").size().items()}, "market": mk["state"], **forward.versions(D, Path(root, "daily", f"{as_of}.parquet"))}, stamp)
    ends = os.path.join(data_dir, "testset", "endings.parquet")
    forward.trust(D, z, pd.read_parquet(ends) if os.path.exists(ends) else None)
    known_, done, changed = forward.settle(had["outcomes"], forward.results(book, D, plan_book), as_of)
    for table, path in ((book, book_path), (plan_book, paths["plans"]), (known_, paths["outcomes"])):
        if len(table):
            table.to_parquet(path + ".tmp", index=False)
            os.replace(path + ".tmp", path)
    names = {(r["n"], r["side"]): r["name"] for r in signals["rules"]}
    lap = {k: [{**r, "a_name": names.get(tuple(r["a"])), "b_name": names.get(tuple(r["b"]))} for r in v] for k, v in res["overlap"].items()}
    both = [{"ticker": t, "name": sec["name"].get(t), "buy": [x["name"] for x in v if x["side"] == "buy"], "short": [x["name"] for x in v if x["side"] == "short"]} for t, v in who.items()]
    strategies = {"agree": sorted([b for b in both if max(len(b["buy"]), len(b["short"])) >= 3 and not (b["buy"] and b["short"])], key=lambda b: -len(b["buy"]) - len(b["short"]))[:15],
                  "differ": sorted([b for b in both if b["buy"] and b["short"]], key=lambda b: -len(b["buy"]) - len(b["short"]))[:15], **lap}
    left = q[~q["shown"]].groupby("why").size().sort_values(ascending=False)
    out = clean({"as_of": as_of, "trade_date": P.sessions_after(as_of, 1), "updated": now.isoformat(timespec="seconds"), "market": mk, "sectors": sectors, "industries": industries, "forming": form, "rows": rows, "strategies": strategies,
                 "looked": len(q), "left": [{"why": k, "n": int(v)} for k, v in left.items()], "stages": {f"{k}_{u}": np.bincount(waves[k][s]["stage"][-1][ok[-1]], minlength=7).tolist() for k in W.CATEGORIES for u, s in (("up", 1), ("dn", -1))},
                 "journal": forward.judge(done, plan_book) | {"rows": len(book), "evenings": int(book["as_of"].nunique()) if len(book) else 0, "since": str(book["as_of"].min()) if len(book) else None, "frozen": int(done["frozen"].sum()) if len(done) else 0, "changed": changed,
                                                     "whole": forward.whole(lines), "log": [{k: x.get(k) for k in ("as_of", "stocks", "setups", "shown", "buys", "shorts", "market", "recorded_at")} for x in forward.evenings(lines)[-30:]][::-1]}})
    with open(os.path.join(root, "intel.json.tmp"), "w") as f:
        json.dump(out, f, allow_nan=False, separators=(",", ":"))
    os.replace(os.path.join(root, "intel.json.tmp"), os.path.join(root, "intel.json"))
    print(f"intelligence {as_of}: market {mk['state']} since {mk['since']}; {len(q)} setups, {len(rows)} shown ({sum(r['side'] == 'buy' for r in rows)} buys, {sum(r['side'] == 'short' for r in rows)} shorts), "
          f"{len(form)} forming; journal {len(book)} rows; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
