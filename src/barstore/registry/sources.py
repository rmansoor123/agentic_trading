"""Reads what each module left tonight and gives it one form (contract.FIELDS). No module is asked to work differently and nothing is ranked or chosen here.
Not every name is taken: of each predicted list the first LISTED, of the board and the ranked setups what their pages show. What is left out is counted (`taken` of read()), and the modules keep their own full lists."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore import plan as PL
from barstore.registry import contract as C, plans as P, shorts as S

LISTED = 5
SIDES = {"long": "buy", "short": "short", "buy": "buy"}
FAMILIES = {"trend": "Price trend", "relative": "Against its market and industry", "reversal": "Short-term reversal", "catalyst": "Reports and news", "group": "Industry and sector", "volatility": "Quiet or moving", "wave": "Stage of its waves", "market": "The market", "positioning": "Shares sold short", "options": "Options"}
DIRECTION, SIZE, TIMING, CATALYST, RELATIVE, RISK = "direction", "size of move", "timing", "catalyst", "relative", "risk"
WAVES = {0: None, 1: "formation", 2: "ignition", 3: "acceleration", 4: "expansion", 5: "maturity", 6: "exhaustion", 7: "decay or failure"}


def _json(p: Path) -> dict:
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}


def _frame(p: Path) -> pd.DataFrame:
    return pd.read_parquet(p) if Path(p).exists() else pd.DataFrame()


def _f(v, n: int = 5):
    try:
        return None if v is None or not np.isfinite(float(v)) else round(float(v), n)
    except (TypeError, ValueError):
        return None


def lead(module, strategy, ticker, side, state, reason, **k) -> dict:
    return {"module": module, "strategy": strategy, "ticker": ticker, "side": side, "state": state, "reason": reason, **k}


def _price(close, share):
    return None if close is None or share is None else _f(close * (1 + share), 4)


# one function a module: (data folder, evening) -> its leads
def plan(data: Path, day: str) -> list[dict]:
    d, key = _json(data / "plan.json"), {"Dip buy": "plan.buy.dip", "Daily Book": "plan.buy.book", "Tested short score": "plan.short.score"}
    if d.get("as_of") != day:
        return []
    return [lead("plan", key[c["source"]], c["ticker"], side, "Selected for paper trading", "One of the three picks a side, written down before the open", every=True, rank=i + 1, of=len(d[k]), entry=c["close"], stop=_price(c["close"], c["stop_pct"]), target=_price(c["close"], c["target_pct"]), stop_share=c["stop_pct"], h=c["hold"], until=c["exit_date"], out="stop, target or time" if c["target_pct"] else "stop or time", good=c["why"], report=c["report_date"])
            for side, k in (("buy", "buys"), ("short", "shorts")) for i, c in enumerate(d[k])]


def system(data: Path, day: str) -> list[dict]:
    d = _json(data / "system.json")
    if d.get("as_of") != day:
        return []
    out = []
    for k, key in (("dips", "system.dip"), ("sector", "system.sector"), ("jumps", "system.jump"), ("book", "system.book")):
        for i, c in enumerate(d.get(k) or []):
            fired = c["state"] == "triggered"
            state = ("Discovered", "High on the Daily Book. The book trades 200 stocks together, this page shows a few") if k == "book" else ("Selected for paper trading", "Its trigger fired; written down before the open") if fired else ("Waiting for trigger", f"Buy after a close above {c['trigger']}" if c.get("trigger") else "Its strategy waits for the market or the month end")
            out.append(lead("system", key, c["ticker"], c["side"], *state, every=fired and k != "book", rank=i + 1, of=len(d[k]), entry=c["close"], trigger=c.get("trigger"), h=P.STRATEGIES[key]["h"], until=c.get("exit_date"), good=[f"{x['label']}: {x['value']}" for x in c.get("checks", []) if x.get("ok")][:6], bad=c.get("against", []), report=c.get("report_date")))
    return out


def practice(data: Path, day: str) -> list[dict]:
    x, out = _frame(data / "practice_log.parquet"), []
    for r in (x[x["as_of"] == day].to_dict("records") if len(x) else []):
        out.append(lead("practice", f"practice.{r['track']}", r["ticker"], "short", "Selected for paper trading", "Among the ten strongest, written down before the open", every=True, rank=int(r["rank"]), of=10, entry=_f(r["ref_close"]), h=5, score=_f(r["strength"]), also_in=["focus"] if r["track"] == "strongest" else []))
    y = _frame(data / "practice_plans_log.parquet")
    for r in (y[y["as_of"] == day].to_dict("records") if len(y) else []):
        pair = r["track"] == "pairs"
        out.append(lead("practice", f"practice.{r['track']}", f"{r['buy']}/{r['short']}" if pair else r["buy"], "pair" if pair else "buy", "Selected for paper trading", "Written down before the open", every=True, h=10, legs=[r["buy"], r["short"]] if pair else None))
    return out


def news(data: Path, day: str) -> list[dict]:
    x = _frame(data / "news_trades_log.parquet")
    return [lead("morning", "news.trades", r["ticker"], r["side"], "Selected for paper trading", "A group or stock moving on news before the open", every=True, h=1, good=[r["source"]]) for r in (x[x["as_of"] == day].to_dict("records") if len(x) else [])]


def strategies(data: Path, day: str) -> list[dict]:
    d = _json(data / "opportunity/journal.json")
    return [lead("strategies", f"rule.{int(r['n'])}.{r['side']}", r["ticker"], r["side"], "Selected for paper trading", "Named by its rule and written into the lead journal before the open", every=True, entry=r["close"], h=int(r["hold"]), stop=_price(r["close"], r["stop"]), target=_price(r["close"], r["target"]), stop_share=r["stop"], until=r["exit_date"], bad=r["limits"])
            for r in d.get("rows", []) if r["as_of"] == day and r["kind"] == "candidate"]


def intel(data: Path, day: str) -> list[dict]:
    d = _json(data / "opportunity/intel.json")
    if d.get("as_of") != day:
        return []
    out = []
    for r in d["rows"]:
        p, wait = r["plan"], r["plan"]["trigger"] == "break"
        out.append(lead("intel", f"setup.{r['category']}.{r['kind']}.{r['side']}", r["ticker"], r["side"], "Waiting for trigger" if wait else "Ready", f"An order at {p['entry']:g}, good for {p['valid']} sessions" if wait else "Can be bought or sold short at the next open", rank=int(r["place"]), of=int(r["of"]), entry=p["entry"], trigger=p["entry"] if wait else None, stop=p["stop"] if p["main"] == "stop" else None, wrong=p["stop"], h=p["hold"], stop_share=(p["stop"] / p["entry"] - 1) if p["main"] == "stop" else None,
                        good=r["for"], bad=r["against"], signs=r["signs"], wave=(f"{r['category']} wave of the ranked setups", r["category"], r["kind"]), scores={k: _f(r[k], 1) for k in ("potential", "direction", "readiness", "alignment", "risk")}, agree=[x["name"] for x in r["agree"]], differ=[x["name"] for x in r["differ"]]))
    for r in d["forming"]:
        out.append(lead("intel", f"forming.{r['category']}.{r['side']}", r["ticker"], r["side"], "Forming", f"Signs of a wave for {r['days']} sessions; it has not broken {r['level']:g}", trigger=_f(r["level"]), h=None, entry=None, close=r["close"], signs=r["signs"], wave=(f"{r['category']} wave forming now", r["category"], "formation"), good=[f"{r['chance']:.0%} of such cases broke out and travelled, {r['usual']:.0%} is usual"], report=r.get("report")))
    return out


READY = {"ready": ("Ready", "Its entry is open"), "approaching": ("Waiting for trigger", "Close to its breakout"), "forming": ("Forming", "Still forming"), "too extended": ("Qualified", "Too far from its average to enter now"), "reports first": ("Qualified", "It reports earnings before the trade would end"), "deteriorating": ("Qualified", "Getting worse since it was first seen"), "expired": ("Expired", "Its time is over"), "invalidated": ("Invalidated", "Its reason is gone")}


def board(data: Path, day: str) -> list[dict]:
    d = _json(data / "opportunity/board.json")
    if d.get("as_of") != day:
        return []
    out = []
    for r in d["rows"]:
        p, state = r["plan"], READY.get(r["ready"], ("Discovered", r["ready"]))
        if r["class"] == "observation":
            state = ("Watchlist", "Its engines do not agree enough")
        elif r["class"] == "invalidated":
            state = ("Invalidated", r.get("why_changed") or "Its reason is gone")
        elif state[0] == "Ready" and r["class"] == "paper":
            state = ("Selected for paper trading", "A simulated account asked for it at the next open") if (r.get("next_order") or {}).get("shares") else ("Paper eligible", "Its past cases paid after costs in both periods; no simulated account had room or wish for it")
        out.append(lead("board", f"board.{r['kind']}.{r['side']}.{r['h']}", r["ticker"], r["side"], *state, own=r.get("id"), exact=bool(r["open"]), first=r.get("first"), rebuilt=bool(r.get("rebuilt")), rank=r.get("rank"), of=r.get("of"), rank_why=r.get("why_rank"), entry=p["entry"], stop=p["stop"], target=p["target"], stop_share=p["stop"] / p["entry"] - 1, h=r["h"], until=r.get("until"), good=r["for"], bad=[*r["against"], *r.get("why_not", [])],
                        engines=sorted(r["engines"]), wave=(f"{r['wave']['type']} wave of the board", r["wave"]["type"], r["wave"]["state"]) if r.get("wave") else None, report=(r.get("report") or {}).get("date") if isinstance(r.get("report"), dict) else r.get("report"), range=r.get("range"), shares=(r.get("next_order") or {}).get("shares")))
    return out


def predicted(data: Path, day: str) -> list[dict]:
    d = _json(data / "opportunity/quant.json")
    if d.get("as_of") != day:
        return []
    return [lead("predicted", f"list.{l['score']}.{l['h']}.{l['side']}", r["ticker"], l["side"], "Discovered", "High on a list that has not passed its tests; the list is followed on paper", rank=i + 1, of=len(l["rows"]), entry=r["close"], h=l["h"], forecast=r, families=r["families"])
            for l in d["lists"] for i, r in enumerate(l["rows"][:LISTED])]


def ideas(data: Path, day: str) -> list[dict]:
    x = _frame(data / "playbook.parquet")
    if x.empty:
        return []
    x = x[x["as_of"].astype(str) == day].sort_values("conviction", ascending=False)
    x["place"] = x.groupby(["side", "bucket"]).cumcount() + 1
    x["of"] = x.groupby(["side", "bucket"])["ticker"].transform("size")
    x = x[x["place"] <= 4 * LISTED]
    return [lead("ideas", f"ideas.{r['setup']}.{r['bucket']}.{SIDES[r['side']]}", r["ticker"], SIDES[r["side"]], "Discovered", "Fits a pattern; its plan was never tested", rank=int(r["place"]), of=int(r["of"]), entry=_f(r["entry"], 4), stop=_f(r["stop"], 4), target=_f(r["target"], 4), stop_share=r["stop"] / r["entry"] - 1, h=_f(r["hold_bars"]), horizon=r["horizon_label"], good=[r["rationale"]] if r["rationale"] else []) for r in x.to_dict("records")]


MODULES = {"plan": plan, "system": system, "practice": practice, "morning": news, "strategies": strategies, "intel": intel, "board": board, "predicted": predicted, "ideas": ideas}


def mentions(data: Path, day: str) -> dict[str, dict[str, str]]:
    """Modules that name a stock without a trade: {ticker: {module: what it says}}."""
    data = Path(data)
    out: dict[str, dict[str, str]] = {}
    say = lambda t, m, w: out.setdefault(t, {}).setdefault(m, w)
    for r in _json(data / "movers.json").get("moves", []) if _json(data / "movers.json").get("as_of") == day else []:
        say(r["ticker"], "movers", f"moved {r['ret']:+.0%}: {r['label']}")
    run = _json(data / "running.json")
    for g in run.get("themes", []) if run.get("as_of") == day else []:
        for r in g["stocks"]:
            say(r["ticker"], "running", f"up {r['gain']:.0%} in {r['days']} sessions with its group, {g['theme']}")
    sc, seen = _json(data / "screens.json"), {}
    for s in sc.get("screens", []) if sc.get("as_of") == day else []:
        for t in s["tickers"]:
            seen.setdefault(t, []).append(s["name"])
    for t, n in seen.items():
        say(t, "screens", f"on {len(n)} of {len(sc['screens'])} screens: {', '.join(n[:3])}{' and more' if len(n) > 3 else ''}")
    for r in (_json(data / "morning.json").get("trending") or {}).get("rows", []):
        say(r["ticker"], "trending", f"trending {'up' if r['side'] > 0 else 'down'}: {r['label']}")
    w = _json(data / "waves.json")
    for r in w.get("stocks", []) if w.get("as_of") == day else []:
        if r.get("main"):
            say(r["t"], "waves", f"{'rising' if r['way'] > 0 else 'falling'} {r['main']} wave, {r['stage'].lower()}")
    return out


def passed(data: Path, day: str) -> list[dict]:
    """Who was looked at and left out, and why: [{ticker, module, side, source, why}]."""
    data, out = Path(data), []
    x = _frame(data / "opportunity/considered.parquet")
    if len(x):
        x = x[(x["as_of"] == day) & ~x["taken"].astype(bool) & x["why"].ne("")]
        out += [{"ticker": r.ticker, "module": "plan" if r.source == "Morning plan" else "practice" if r.source.startswith("Practice") else "system" if r.source in ("Leader dip", "Sector leaders", "Jump fade") else "strategies", "side": r.side, "source": r.source, "why": r.why} for r in x.itertuples()]
    p = _json(data / "plan.json")
    out += [{"ticker": r["ticker"], "module": "plan", "side": r["side"], "source": "Morning plan", "why": r["why"]} for r in p.get("left_out", [])] if p.get("as_of") == day else []
    o = _frame(data / "opportunity/opportunities.parquet")
    if len(o):
        o = o[(o["as_of"] == day) & ~o["shown"].astype(bool)]
        out += [{"ticker": r.ticker, "module": "intel", "side": r.side, "source": f"{r.kind}, {r.category} wave", "why": r.why} for r in o.itertuples()]
    b = _frame(data / "opportunity/board/leads.parquet")
    if len(b):
        b = b[(b["as_of"] == day) & b["class"].isin(["observation", "invalidated"])]
        out += [{"ticker": r.ticker, "module": "board", "side": r.side, "source": f"{r.kind}, {r.h} sessions", "why": "its engines do not agree enough" if r[b.columns.get_loc("class") + 1] == "observation" else "its reason is gone"} for r in b.itertuples()]
    return out


def evidence_of(t: str, side: str, k: dict) -> tuple[list[dict], dict]:
    """What the engines say about a stock, by family, for and against this side: ([{family, kind, says, for}], {family: "for" | "against" | "no side"}). Measures of one family say the same thing in several ways, so a family speaks once."""
    sg, out = (1 if side == "buy" else -1), []
    q, r, e = (k[n].loc[t] if len(k[n]) and t in k[n].index else None for n in ("quant", "regime", "engines"))
    place = lambda n: _f(k["places"][n].get(t)) if n in k["places"] else None
    def add(fam, kind, says, way):
        out.append({"family": fam, "kind": kind, "says": says, "for": None if not way else bool(way * sg > 0)})
    lean = lambda p: 0 if p is None else 1 if p >= .8 else -1 if p <= .2 else 0
    if (p := place("momentum")) is not None:
        add("trend", DIRECTION, f"its year and half year are ahead of {p:.0%} of stocks", lean(p))
    if (p := place("residual")) is not None:
        add("relative", RELATIVE, f"beyond its market and industry it is ahead of {p:.0%}", lean(p))
    if (p := place("reversal")) is not None and lean(p):
        add("reversal", TIMING, "it fell hard over the last days; such falls tend to come back a little" if p >= .8 else "it rose hard over the last days; such rises tend to fade a little", lean(p))
    if (p := place("drift")) is not None and lean(p):
        add("catalyst", CATALYST, "its last report and the move on it were good" if p >= .8 else "its last report or the move on it was bad", lean(p))
    if r is not None and isinstance(r["group_name"], str) and r["group_name"] != "unclear":
        add("group", RELATIVE, f"its industry is {r['group_name']}", {"emerging leadership": 1, "accelerating": 1, "established": 1, "recovery": 1, "deteriorating": -1, "emerging weakness": -1, "lagging": -1}.get(r["group_name"], 0))
    if (p := place("large_21")) is not None:
        add("volatility", SIZE, f"likelier to move far within a month than {p:.0%} of stocks; that says nothing about the side", 0)
    if e is not None:
        for c in ("medium", "short"):
            u, d = WAVES.get(int(e[f"{c}_up_state"])), WAVES.get(int(e[f"{c}_dn_state"]))
            if u or d:
                add("wave", TIMING, f"{c} wave: " + " and ".join(x for x in (u and f"up, {u}", d and f"down, {d}") if x), 0 if u and d else (1 if u else -1) * (-1 if (u or d) in ("decay or failure", "exhaustion") else 1))
                break
    m = k.get("market") or {}
    if m.get("state"):
        add("market", DIRECTION, f"the market is {m['state']}", 1 if "bullish" in m["state"] or m["state"] == "recovery" else -1 if "bearish" in m["state"] or m["state"] in ("stress", "rolling over") else 0)
    f = k["facts"].get(t) or {}
    if f.get("si") is not None and f["si"] >= S.CROWDED:
        add("positioning", RISK, f"{f['si']:.0%} of its shares are sold short", 0)
    o = k["options"].get(t)
    if o:
        add("options", SIZE, o["says"], 0)
    fam: dict[str, str] = {}
    for x in out:
        w = "no side" if x["for"] is None else "for" if x["for"] else "against"
        fam[x["family"]] = w if fam.get(x["family"]) in (None, w, "no side") else "mixed"
    return out, fam


def context(data: Path, day: str, tickers) -> dict:
    """Everything the records share: {quant, places, regime, engines, market, facts, options, upcoming, sid}."""
    data, opp = Path(data), Path(data, "opportunity")
    by = lambda f: x.set_index("ticker") if len(x := _frame(f)) else x
    quant, regime, engines = by(opp / f"quant/scores/{day}.parquet"), by(opp / f"board/regimes/{day}.parquet"), by(opp / f"board/engines/{day}.parquet")
    places = {c: x[c].astype(float).rank(pct=True).to_dict() for x, cols in ((quant, ("momentum", "residual", "reversal", "drift")), (engines, ("large_21",))) if len(x) for c in cols if c in x}
    from barstore.registry import options as OP
    page = _json(opp / "board.json")
    intel_ = _json(opp / "intel.json")
    up = _frame(opp / f"board/reports/{day}.parquet")
    old = _frame(opp / "opportunities.parquet")
    return {"quant": quant, "places": places, "regime": regime, "engines": engines, "market": (page.get("regime") or {}).get("market") if page.get("as_of") == day else None, "industries": {x["name"]: x["state"] for x in (page.get("regime") or {}).get("industries", [])}, "sectors": {x["name"]: x for x in intel_.get("sectors", [])}, "facts": S.facts(data, tickers, day),
            "options": OP.latest(data, day), "upcoming": dict(zip(up["ticker"], up["report_date"].astype(str).str[:10])) if len(up) else {}, "sid": dict(zip(old["ticker"], old["sid"])) if len(old) else {}, "stamp": _json(data / "morning.json").get("macro", {}) or {}}


def record(x: dict, day: str, stamp: str, strategies_: dict, k: dict, names: list[str]) -> dict:
    """One whole opportunity. What nobody knows stays None. The id and the lifecycle are put in by store.py."""
    from barstore.lab import execution as X
    r, s, t, side = C.blank(), strategies_[x["strategy"]], x["ticker"], x["side"]
    f = k["facts"].get((x.get("legs") or [t])[0]) or {}
    says, fam = evidence_of(t, side, k) if side in ("buy", "short") else ([], {})
    h = x.get("h") or (s["horizon"] if isinstance(s["horizon"], int) else None)
    close = x.get("entry") or x.get("close") or f.get("close")
    q = x.get("forecast") or {}
    gi = k["regime"].loc[t] if len(k["regime"]) and t in k["regime"].index else None
    usual = _f(f["vol_21"] * h ** .5) if f.get("vol_21") and h else None
    short = None
    if side in ("short", "pair"):
        g = k["facts"].get(x["legs"][1]) or {} if side == "pair" else f
        short = S.look(g, int(h) if h else None, x.get("stop_share") if (x.get("stop_share") or 0) > 0 else None, next((z["worst"] for z in [*s["tests"], *s["context"]] if z.get("worst")), None))
    r["identity"] = {"id": None, "security": k["sid"].get(t) or None, "ticker": t, "name": f.get("name"), "strategy": x["strategy"], "strategy_version": s["version"]}
    r["time"] = {"discovered": x.get("first") or day, "recorded_at": stamp, "as_of": day, "session": PL.sessions_after(day, 1), "expiry": x.get("until") or (PL.sessions_after(day, int(h)) if h else None)}
    r["origin"] = {"module": x["module"], "also_in": x.get("also_in") or [], "engine": x.get("engines"), "model": "src/barstore/quant/models.json" if x["module"] == "predicted" else None, "signals": x.get("signs") or x.get("good") or []}
    r["classification"] = {"personas": names, "side": side, "horizon": h or x.get("horizon"), "kind": s["name"]}
    sec = k["sectors"].get(f.get("sector")) or {}
    r["market"] = {"regime": (k["market"] or {}).get("state"), "industry": f.get("industry"), "industry_state": gi["group_name"] if gi is not None and isinstance(gi["group_name"], str) else k["industries"].get(f.get("industry")), "sector": f.get("sector"), "sector_strength": sec.get("state"), "macro": k["stamp"].get("stance") if k["stamp"].get("last_session") == day else None}
    r["evidence"] = {"for": [*(x.get("good") or []), *[z["says"] for z in says if z["for"]]], "against": [*(x.get("bad") or []), *[z["says"] for z in says if z["for"] is False]], "history": s["history"], "forward": s["forward"]["class"], "eligibility": s["eligibility"], "context": [c["what"] + ": another plan (" + ", ".join(c["differs"]) + ")" for c in s["context"]], "families": {"sides": fam, "says": says}}
    rg = (x.get("range") or {})
    r["forecast"] = {"direction": _f(q.get("rose"), 4), "magnitude": _f(q.get("move"), 4) if q else _f(k["engines"]["large_21"].get(t), 4) if len(k["engines"]) and "large_21" in k["engines"] else None, "expected_return": None, "uncertainty": {"past_cases": rg["cases"], "ended_between": [rg["end"][0], rg["end"][-1]]} if rg.get("end") else {"worst": _f(q.get("worst"), 4)} if q else None,
                     "note": "Chance to rise over the holding time. It was right about as often as a coin." if q else "Its place among all stocks by how likely a large move within a month is (0.90: likelier than 90 of 100 stocks). A place, not a probability, and no side." if len(k["engines"]) else None}
    w = x.get("wave")
    r["wave"] = {"definition": w and w[0], "horizon": w and w[1], "stage": w and w[2], "signs": x.get("signs")}
    r["plan"] = {"entry": {"how": s["plan"]["entry"], "price": _f(close, 4)}, "trigger": x.get("trigger"), "target": x.get("target"), "stop": x.get("stop"), "invalidation": x.get("wrong") or x.get("stop"), "exit": s["plan"]["exit"]}
    d = f.get("dollars")
    bad = "its latest price is from " + f["last_price"] if f.get("last_price") and f["last_price"] < day else None if f.get("last_price") else "no prices"
    r["feasibility"] = {"dollars_a_day": _f(d, 0), "cost_one_way": _f(X.one_way(np.array([d]), np.array([f.get("vol_21") or np.nan]))[0]) if d else None, "borrow": short, "execution": s["plan"]["execution"], "data": bad or "prices of the evening"}
    r["ranking"] = {"source_rank": x.get("rank"), "of": x.get("of"), "version": None, "why": x.get("rank_why"), "qualities": None}
    rep = x.get("report") or k["upcoming"].get(t)
    r["risk"] = {"usual_move": usual, "adverse": _f(f.get("down_5") if side == "buy" else f.get("up_5"), 4), "gap": _f(f.get("gap_down") if side == "buy" else f.get("gap_up"), 4), "stressed": short["stressed"] if short else _f(f.get("down_5"), 4), "report": rep if rep and r["time"]["expiry"] and rep <= r["time"]["expiry"] else None, "concentration": None}
    r["lifecycle"] = {"state": x["state"], "reason": x["reason"], "since": day, "outcome": None}
    r["provenance"] = {"features": f"quant/scores/{day}.parquet" if t in k["quant"].index else None, "models": r["origin"]["model"], "data": {"prices": day, "market": (k["market"] or {}) and day}, "evidence": [z["source"] for z in s["tests"]], }
    return r


def read(data, day: str) -> tuple[list[dict], dict]:
    """(all leads of the evening, {module: how many were taken, or what went wrong})."""
    out, taken = [], {}
    for n, f in MODULES.items():
        try:
            got = f(Path(data), day)
            out += got
            taken[n] = {"leads": len(got), "problem": None if got else "nothing of this evening"}
        except Exception as e:                                                          # noqa: BLE001: one module's trouble must not hide the others, and is said
            taken[n] = {"leads": 0, "problem": f"{type(e).__name__}: {e}"}
    return out, taken
