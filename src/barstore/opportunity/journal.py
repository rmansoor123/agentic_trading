"""The lead journal: every lead written down the evening before it can trade, with why, what the evidence is worth and what was known, and later what became of it. Rows are only ever added.

Leads come from two places. (1) The lists that already exist: Morning plan, Leader dip, Sector leaders, Jump fade, practice lists. (2) Research candidates: new signals of the strategies whose baseline test
made money after costs and beat the average stock (grades promising and inconclusive). A rejected or restricted rule makes no candidate.
Results are not worked out here: lists use plan.trades, strategies the trades of the strategies job, so a trade shows the same result on every page."""
from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd

from barstore import plan as P
from barstore.lab import engine as E

COLUMNS = ["as_of", "side", "ticker", "name", "industry", "source", "kind", "n", "stop", "target", "hold", "exit_date", "close", "dollars", "grade", "evidence", "limits", "known", "recorded_at", "sid", "known_at"]
POOL = ["as_of", "sid", "ticker", "side", "source", "n", "hold", "rank", "score", "taken", "why", "recorded_at"]                 # everybody who was considered, taken or not
PER_RULE = 5                                            # a month-end rule can name two hundred stocks: the most traded ones are written down, the number left out is kept
GOOD = ("under validation", "promising", "inconclusive")
SHOWN = ("r_21", "r_126", "rs_252", "own_63", "i_63", "hi_252", "d_200", "atr", "v_5", "sales_g", "margin", "profit_y", "shares_g", "e_age", "e_beat", "e_move", "si", "si_days", "dollars", "cap")      # written into the journal
OLDER, UNPROVEN = "Older test", "Not validated"
LISTS = {                                               # the lists that existed before Phase 1, measured again on 2026-12-31 with companies now gone, costs and the shared engine (docs/research/code/older_lists.py)
    "Dip buy": (OLDER, "A dip in a leader, bought as it turns up. A practice idea without a passed test.", ["No test of this rule has passed."]),
    "Daily Book": ("Inconclusive", "Replayed as 200 stocks with companies now gone, before costs: +21% a year from 2014 to 2021, +37% from 2022 to 2026, 66% and 70% of months up.", ["It replaces about half its stocks every day. At our assumed costs that takes more than it makes.", "Tested as a group of 200 stocks: one pick alone says little.", "Partly chosen on the years it was judged on."]),
    "Tested short score": ("Inconclusive", "14,339 past trades since 2014 with the 20% stop: 0.0% a trade after costs, +0.2 points against the average stock.", ["The true lead is likely between −0.2 and +0.6 points, so it may be nothing.", "Behind the average stock before 2020; all of the lead came later.", "The stop halves the lead, and a gap can jump over it: the worst trade lost one and a half times what was put in."]),
    "Practice short, strongest": ("Inconclusive", "15,655 past trades since 2014: +0.2% a trade after costs, +0.5 points against the average stock.", ["The true lead is likely between −0.1 and +1.0 points.", "Behind the average stock before 2019; all of the lead came later.", "The worst pick lost almost nine times what was put in."]),
    "Practice short, bigger names": ("Inconclusive", "13,431 past trades since 2014: +0.2% a trade after costs, +0.4 points against the average stock.", ["The true lead is likely between −0.1 and +0.9 points.", "Behind the average stock before 2020; all of the lead came later.", "The worst pick lost four times what was put in."]),
    "Leader dip": ("Inconclusive", "5,427 past trades since 2014: +0.9% a trade after costs, +0.2 points against the average stock.", ["The true lead is likely between −0.5 and +0.9 points, so it may be nothing.", "The steadiest of 150 rule sets, picked after seeing the results.", "Slightly behind the S&P 500."]),
    "Sector leaders": ("Inconclusive", "7,442 past trades since 2014 with the market rule: +0.9% a trade after costs, +0.4 points against the average stock.", ["The true lead is likely between −1.0 and +1.9 points.", "Behind the average stock since 2021."]),
    "Jump fade": (UNPROVEN, "Without its news filter, which cannot be tested on companies now gone, the rule has no lead: 12,366 trades since 2014, −0.2 points against the average stock.", ["The earlier lead of 1.3 points came from a test on companies that still trade.", "The worst trade lost over seven times its size."]),
}
LIVING = "Tested only on companies that still trade, before costs."
BORROW = "Not known whether shares can be borrowed, or at what fee."


def of_rule(r: dict, tried: int) -> tuple[str, str, list[str]]:
    """(grade, evidence, limits) of a strategy from its row in system/results.json."""
    pts = lambda v: f"{v:+.1f}".replace("-", "−")
    text = f"{r['trades']:,} past trades since {r['since']}: {pts(r['net'])}% a trade after costs, {pts(r['ex'])} points against the average stock."
    out = [f"The true lead is likely between {pts(r['low'])} and {pts(r['high'])} points, so it may be nothing."]
    if (1 if r.get("p_all") is None else r["p_all"]) >= .05:
        out.append(f"{tried} rule versions were tried. Counting them all, this one does not stand out from luck.")
    if (r["since"] or "2014") > "2014":
        out.append(f"Judged only since {r['since']}: earlier data on companies now gone is missing.")
    if (r["early"] or 0) <= 0 or (r["late"] or 0) <= 0:
        out.append("Ahead of the average stock in only one half of the years.")
    if (r["double_cost"] or 0) <= 0:
        out.append("The lead is gone if costs are twice what we assume.")
    if (r["n"], r["side"]) == (14, "short"):
        out.append("It lost money from 2003 to 2013 in an older test.")
    return {"promising": "Ahead, may be luck", "inconclusive": "Inconclusive", "under validation": "Under validation"}[r["grade"]], text, out


def about_stock(side: str, f: dict, report: str | None, exit_date: str | None, doubtful: str | None) -> list[str]:
    """What speaks against this very trade."""
    out, v = [], lambda k: f.get(k) if f.get(k) is not None and np.isfinite(f.get(k)) else None
    if report and exit_date and report <= exit_date:
        d = dt.date.fromisoformat(report)
        out.append(f"Reports earnings on {d:%b} {d.day}, before the exit.")
    if doubtful:
        d = dt.date.fromisoformat(doubtful)
        out.append(f"Its price record has a doubtful day ({d:%b} {d.day}, {d.year}), so figures that reach back over it may be wrong.")
    if side == "short":
        out.append(BORROW)
        if (v("si") or 0) >= .15:
            out.append(f"{v('si'):.0%} of its shares are already sold short: a squeeze can be violent.")
    if (v("atr") or 1) < .006:
        out.append("Its price barely moves, as when a takeover is agreed: there may be nothing left to gain.")
    if (v("listed") or 252) < 252:
        out.append("Listed for less than a year, so its one-year figures are missing.")
    return out


def candidates(signals: dict, results: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """(research candidates among today's new signals; one row a rule: how many it named, how many are written down; every new signal of every rule, with why it was not taken). signals: data/strategy_signals.json."""
    graded, rows, rules, pool = {(r["n"], r["side"]): r for r in results["traded"]}, [], [], []
    for s in signals["rules"]:
        r = graded.get((s["n"], s["side"]))
        new = [x for x in s["now"] if x["new"]]
        free = [x for x in new if not signals["stocks"][x["t"]]["held"]]
        bar = ("the rule has no grade" if not r else f"the rule is {r['grade']}" if r["grade"] not in GOOD else "the rule lost money after costs" if not r["net"] > 0 else "the rule fell behind the average stock" if not r["ex"] > 0 else None)
        for k, x in enumerate(new, 1):
            held = signals["stocks"][x["t"]]["held"]
            why = bar or ("price held in place, probably a takeover" if held else f"not among the {PER_RULE} most traded" if x not in free[:PER_RULE] else None)
            pool.append({"as_of": signals["as_of"], "ticker": x["t"], "side": s["side"], "source": s["name"], "n": s["n"], "hold": s["hold"], "rank": k, "score": signals["stocks"][x["t"]]["dollars"], "taken": why is None, "why": why or ""})
        if bar:
            continue
        for x in free[:PER_RULE]:                                  # the job sorts them by dollars traded
            q = signals["stocks"][x["t"]]
            grade, text, limits = of_rule(r, results["tried"])
            rel = lambda level: None if level is None or not q["p"] else level / q["p"] - 1
            rows.append({"as_of": signals["as_of"], "side": s["side"], "ticker": x["t"], "name": q["name"], "industry": q["industry"], "source": s["name"], "kind": "candidate", "n": s["n"], "stop": rel(x["stop"]), "target": rel(x["target"]),
                         "hold": s["hold"], "exit_date": x["out"], "close": q["p"], "dollars": q["dollars"], "grade": grade, "evidence": text, "limits": limits})
        rules.append({"n": s["n"], "side": s["side"], "name": s["name"], "rule": s["rule"], "grade": r["grade"], "named": len(new), "takeover": len(new) - len(free), "written": min(len(free), PER_RULE), "evidence": of_rule(r, results["tried"])[1], "limits": of_rule(r, results["tried"])[2], "hold": s["hold"],
                      "running": [{**{k: x[k] for k in ("t", "entry", "out", "so_far")}, "name": signals["stocks"][x["t"]]["name"]} for x in s["now"] if not x["new"] and not signals["stocks"][x["t"]]["held"]][:PER_RULE],
                      "running_all": sum(not x["new"] for x in s["now"])})
    return rows, rules, pool


def listed(plan: pd.DataFrame, system: pd.DataFrame, practice: pd.DataFrame, dips: pd.DataFrame, hold: int, dip_hold: int, system_hold: int) -> list[dict]:
    """The leads of the lists that exist already, in the journal's words."""
    out = []

    def add(x, side, source, hold):
        grade, text, limits = LISTS[source]
        out.append({"as_of": x["as_of"], "side": side, "ticker": x["ticker"], "name": x["name"], "source": source, "kind": "list", "n": None, "stop": x.get("stop"), "target": x.get("target"), "hold": hold,
                    "exit_date": P.sessions_after(x["as_of"], hold), "grade": grade, "evidence": text, "limits": limits + ([LIVING] if grade == OLDER else []), "recorded_at": x["recorded_at"]})
    for x in plan.to_dict("records"):
        add(x, x["side"], x["source"], P.HOLD[x["side"]])
    for x in system.to_dict("records"):
        add(x, x["side"], x["source"], system_hold)
    for x in practice.to_dict("records"):
        add(x, "short", {"strongest": "Practice short, strongest", "bigger": "Practice short, bigger names"}[x["track"]], hold)
    for x in dips[dips["track"].eq("dips")].to_dict("records"):
        add({"as_of": x["as_of"], "ticker": x["buy"], "name": x["buy_name"], "recorded_at": x["recorded_at"]}, "buy", "Dip buy", dip_hold)
    return out


def considered(plan: dict, book: pd.DataFrame, bigger: dict, strongest: pd.DataFrame, system: dict, moves: dict, dips: dict, as_of: str, hold: int, dip_hold: int, system_hold: int) -> list[dict]:
    """Everybody the daily lists looked at on one evening, taken or not, and why not. Files of another day are not used."""
    out = []

    def add(source, side, hold, rows):
        seen = set()
        for k, (ticker, score, why) in enumerate(rows, 1):
            if ticker not in seen:
                seen.add(ticker)
                out.append({"as_of": as_of, "ticker": ticker, "side": side, "source": source, "n": None, "hold": hold, "rank": k, "score": score, "taken": why is None, "why": why or ""})
    if plan.get("as_of") == as_of:
        left = {(x["ticker"], x["side"]): x["why"] for x in plan["left_out"]}
        for side, key, last in (("buy", "buys", "Daily Book"), ("short", "shorts", "Tested short score")):
            took = {x["ticker"] for x in plan[key]}
            pool = [(x["ticker"], None) for x in dips.get("buys", [])] if side == "buy" and dips.get("as_of") == as_of else []
            b = book[(book["as_of"].astype(str) == as_of) & (book["side"] == "long")].sort_values("score", ascending=False)
            pool += list(b[["ticker", "score"]].itertuples(index=False, name=None)) if side == "buy" else [(x["ticker"], x["strength"]) for x in bigger.get("leads", [])] if bigger.get("as_of") == as_of else []
            add("Morning plan", side, P.HOLD[side], [(t, s, None if t in took else left.get((t, side), "three stronger picks, or it failed a price check")) for t, s in pool])
    if bigger.get("as_of") == as_of:
        took = {x["ticker"] for x in bigger["leads"]}
        add("Practice short, bigger names", "short", hold, [(x["ticker"], x["strength"], None if x["ticker"] in took else "not among the ten strongest, or three of its sector were") for x in bigger.get("ranked", bigger["leads"])])
    if len(strongest) and str(strongest["as_of"].iloc[0]) == as_of:
        add("Practice short, strongest", "short", hold, [(t, s, None if k < 10 else "not among the ten strongest") for k, (t, s) in enumerate(strongest[["ticker", "strength"]].itertuples(index=False, name=None))])
    if system.get("as_of") == as_of:
        for key, source in (("dips", "Leader dip"), ("sector", "Sector leaders")):
            add(source, "buy", system_hold, [(x["ticker"], None, None if x["state"] == "triggered" else "waiting: " + (", ".join(c["label"].lower() for c in x["checks"] if not c["ok"]) or "not every check is met")) for x in system[key]])
    if moves.get("as_of") == as_of:
        took = {x["ticker"] for x in system.get("jumps", [])} if system.get("as_of") == as_of else set()
        add("Jump fade", "short", system_hold, [(x["ticker"], x["ret"], None if x["ticker"] in took else "rose less than 10%" if x["ret"] < .1 else f"news behind it: {x['label'].lower()}" if x["reason"] != "none" else "trades too little, or its price is held in place")
                                                for x in moves["moves"] if x["ret"] > 0])
    return out


def write_pool(old: pd.DataFrame | None, new: list[dict], sids: dict[str, str], now: str) -> pd.DataFrame:
    """The population with one evening added. An evening that is written is never changed: a source that is there already stays as it was."""
    x = pd.DataFrame(new, columns=POOL).assign(recorded_at=now)
    if x.empty:
        return old if old is not None else x
    x["sid"] = x["ticker"].map(sids).fillna("").astype(str)
    x = x.astype({k: "float64" for k in ("n", "hold", "rank", "score")}).drop_duplicates(["as_of", "side", "source", "ticker"])
    if old is None or old.empty:
        return x.reset_index(drop=True)
    have = set(map(tuple, old[["as_of", "source", "side"]].drop_duplicates().to_numpy()))
    x = x[[tuple(k) not in have for k in x[["as_of", "source", "side"]].to_numpy()]]
    return pd.concat([old, x], ignore_index=True) if len(x) else old


def quality(pool: pd.DataFrame, D) -> list[dict]:
    """Did the choice help? Per source and side: those taken against those passed over, both held equally long from the next open, without stops or costs, against the average stock of that evening.
    D: system.detectors.Data that ends today. Only outcomes that are over and can be trusted count."""
    from barstore.opportunity import outcomes as O, features as F
    if pool.empty:
        return []
    o = D.o.to_numpy()
    w = {"open": o, "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy(), "later": O.next_open(o)}
    spy, ok, day = {k: D.spy_bars[k][:, 0] for k in ("open", "close")}, F.eligible(D).to_numpy(), {d: i for i, d in enumerate(D.I)}
    p = pool.assign(t=pool["as_of"].map(day), j=pool["ticker"].map(D.pos), ret=np.nan, state=O.PENDING)
    p = p[p["t"].notna() & p["j"].notna()].astype({"t": int, "j": int})
    p["ex"] = np.nan
    for (hold, t), g in p.groupby(["hold", "t"]):
        h, all_ = int(hold), np.flatnonzero(ok[t])
        a = O.follow(w, np.full(len(all_), t), all_, spy, horizons=(h,), lost=D.lost)
        base = a[f"ret_{h}"][np.isin(a[f"state_{h}"], O.USABLE)]
        r = O.follow(w, g["t"].to_numpy(), g["j"].to_numpy(), spy, horizons=(h,), lost=D.lost)
        p.loc[g.index, "state"] = r[f"state_{h}"]
        if len(base):
            p.loc[g.index, "ex"] = r[f"ret_{h}"] - base.mean()
    p["ex"] = p["ex"].where(p["state"].isin(O.USABLE)) * np.where(p["side"].eq("buy"), 1, -1)
    out = []
    for (source, side), g in pool.groupby(["source", "side"], sort=True):
        q = p.loc[p.index.intersection(g.index)]
        one = lambda m, z: {"named": int(m.sum()), "over": int(z["ex"].notna().sum()), "ex": None if z["ex"].notna().sum() == 0 else round(float(z["ex"].mean()), 5)}
        out.append({"source": source, "side": side, "taken": one(g["taken"], q[q["taken"]]), "left": one(~g["taken"], q[~q["taken"]]), "evenings": int(g["as_of"].nunique())})
    return out


def write(old: pd.DataFrame | None, new: list[dict], now: str) -> pd.DataFrame:
    """The journal with the new rows. What is written is never changed: a lead already there (same evening, side, stock and source) stays as it was."""
    x = pd.DataFrame(new)
    if x.empty:
        return old if old is not None else pd.DataFrame(columns=COLUMNS)
    x = x.reindex(columns=COLUMNS)
    x["recorded_at"] = x["recorded_at"].where(x["recorded_at"].notna(), now)
    for k in ("limits", "known"):
        x[k] = [v if isinstance(v, str) else json.dumps(v if isinstance(v, (list, dict)) else None) for v in x[k]]
    x = x.astype({k: "float64" for k in ("n", "stop", "target", "hold", "close", "dollars")})
    key = ["as_of", "side", "ticker", "source"]
    x = x.drop_duplicates(key)
    old = None if old is None else old.reindex(columns=COLUMNS)
    if old is not None and len(old):
        have = set(map(tuple, old[key].to_numpy()))
        x = x[[tuple(k) not in have for k in x[key].to_numpy()]]
    late = [r["recorded_at"] >= opens_at(r["as_of"]) for r in x[["as_of", "recorded_at"]].to_dict("records")]
    if any(late):
        raise ValueError(f"written after the open it would trade at: {x.loc[late, ['as_of', 'ticker', 'source']].to_numpy().tolist()[:5]}")
    if old is None or old.empty:
        return x.reset_index(drop=True)
    return pd.concat([old, x], ignore_index=True) if len(x) else old


def opens_at(as_of: str) -> str:
    """The moment a lead of that evening could first trade, in UTC as the journal writes times."""
    from zoneinfo import ZoneInfo
    d = dt.datetime.combine(dt.date.fromisoformat(P.sessions_after(as_of, 1)), dt.time(9, 30), ZoneInfo("America/New_York"))
    return d.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def results(journal: pd.DataFrame, bars: dict[str, pd.DataFrame], spy: pd.DataFrame, trades: pd.DataFrame) -> list[dict]:
    """What became of every lead: status (waiting, open, closed, no_fill), days, ret before costs, net after costs, vs_spy before costs. trades: data/strategy_trades.parquet."""
    out: list[dict | None] = [None] * len(journal)
    j = journal.reset_index(drop=True)
    done = {(int(x.n), x.side, x.ticker, x.d): x for x in trades.itertuples()} if len(trades) else {}
    cost = lambda r, days: float(2 * E.costs(np.array([r["dollars"] if r["dollars"] == r["dollars"] else 0.0]))[0] + (E.BORROW * days / 252 if r["side"] == "short" else 0.0))
    for hold, g in j[j["kind"].eq("list")].groupby("hold"):
        for i, x in zip(g.index, P.trades(g, bars, spy, {"buy": int(hold), "short": int(hold)})):
            r = j.loc[i]
            out[i] = {k: x[k] for k in ("status", "days", "entry", "last", "exit_date", "how", "ret", "vs_spy")} | {"net": None if x["ret"] is None else x["ret"] - cost(r, x["days"])}
    for i, r in j[j["kind"].eq("candidate")].iterrows():
        x = done.get((int(r["n"]), r["side"], r["ticker"], r["as_of"]))
        if x is None or x.state == "new":
            later = [d for d in spy.index if d > r["as_of"]]
            out[i] = {"status": "waiting" if not later else "no_fill", "days": 0, "entry": None, "last": None, "exit_date": None, "how": None, "ret": None, "vs_spy": None, "net": None}
        else:
            out[i] = {"status": x.state, "days": int(x.days), "entry": None, "last": None, "exit_date": x.exit if x.state == "closed" else None, "how": None, "ret": float(x.gross), "net": float(x.r), "vs_spy": float(x.spy + x.gross - x.r)}
    return out


def summary(rows: list[dict]) -> list[dict]:
    """One line a source and side: how many are waiting, open and closed, and the closed ones' average. Fewer than 30 closed leads prove nothing; the page says so."""
    out = []
    for (source, side), g in pd.DataFrame(rows).groupby(["source", "side"], sort=True):
        c = g[g["status"].eq("closed")]
        f = lambda v: None if not len(c) or not np.isfinite(v) else round(float(v), 5)
        out.append({"source": source, "side": side, "kind": g["kind"].iloc[0], "waiting": int(g["status"].eq("waiting").sum()), "open": int(g["status"].eq("open").sum()), "closed": len(c),
                    "win": f((c["net"].astype(float) > 0).mean()), "net": f(c["net"].astype(float).mean()), "vs_spy": f(c["vs_spy"].astype(float).mean()), "worst": f(c["net"].astype(float).min())})
    return out
