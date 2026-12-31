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

COLUMNS = ["as_of", "side", "ticker", "name", "industry", "source", "kind", "n", "stop", "target", "hold", "exit_date", "close", "dollars", "grade", "evidence", "limits", "known", "recorded_at"]
PER_RULE = 5                                            # a month-end rule can name two hundred stocks: the most traded ones are written down, the number left out is kept
GOOD = ("under validation", "promising", "inconclusive")
SHOWN = ("r_21", "r_126", "rs_252", "own_63", "i_63", "hi_252", "d_200", "atr", "v_5", "sales_g", "margin", "profit_y", "shares_g", "e_age", "e_beat", "e_move", "si", "si_days", "dollars", "cap")      # written into the journal
OLDER = "Older test"
LISTS = {                                               # the lists that existed before Phase 1: what their own test said, and its weak spots
    "Dip buy": (OLDER, "A dip in a leader, bought as it turns up. A practice idea without a passed test.", ["No test of this rule has passed."]),
    "Daily Book": (OLDER, "Tested as 200 stocks together, 2022 to 2026: 78% of months up.", ["Tested as a group of 200 stocks: one pick alone says little.", "Partly chosen on the years it was judged on."]),
    "Tested short score": (OLDER, "Ten names a day over 13 years with a 20% stop: 0.4 points a list ahead of the S&P 500.", ["A gap can jump over the stop: the worst trade lost one and a half times what was put in."]),
    "Practice short, strongest": (OLDER, "Ten names a day over 13 years: 0.8 points a list ahead of the S&P 500.", ["About zero from 2014 to 2019; all of the lead came later.", "The worst pick lost over eight times what was put in."]),
    "Practice short, bigger names": (OLDER, "Ten names a day with $20M or more traded, over 13 years: 0.7 points a list ahead of the S&P 500.", ["The worst pick lost five times what was put in."]),
    "Leader dip": (OLDER, "Since 2014 it was 0.4 to 0.6 points a trade ahead of the S&P 500.", ["The steadiest of 150 rule sets, picked after seeing the results."]),
    "Sector leaders": ("Inconclusive", "With the market rule 0.4 points a trade ahead of the average stock since 2014.", ["Behind the average stock since 2021."]),
    "Jump fade": (OLDER, "3,992 cases since 2021: 1.3 points a trade ahead of the S&P 500.", ["Behind in 2023 and 2025.", "The worst trade lost over nine times its size."]),
}
LIVING = "Tested only on companies that still trade, before costs."
BORROW = "Not known whether shares can be borrowed, or at what fee."


def of_rule(r: dict, tried: int) -> tuple[str, str, list[str]]:
    """(grade, evidence, limits) of a strategy from its row in system/results.json."""
    pts = lambda v: f"{v:+.1f}".replace("-", "−")
    text = f"{r['trades']:,} past trades since {r['since']}: {pts(r['net'])}% a trade after costs, {pts(r['ex'])} points against the average stock."
    out = [f"The true lead is likely between {pts(r['low'])} and {pts(r['high'])} points, so it may be nothing."]
    if r["grade"] == "promising":
        out.append(f"{tried} rule versions were tried. Counting them all, this one does not stand out from luck.")
    if (r["since"] or "2014") > "2014":
        out.append(f"Judged only since {r['since']}: earlier data on companies now gone is missing.")
    if (r["early"] or 0) <= 0 or (r["late"] or 0) <= 0:
        out.append("Ahead of the average stock in only one half of the years.")
    if (r["double_cost"] or 0) <= 0:
        out.append("The lead is gone if costs are twice what we assume.")
    if (r["n"], r["side"]) == (14, "short"):
        out.append("It lost money from 2003 to 2013 in an older test.")
    return {"promising": "Promising", "inconclusive": "Inconclusive", "under validation": "Under validation"}[r["grade"]], text, out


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


def candidates(signals: dict, results: dict) -> tuple[list[dict], list[dict]]:
    """(research candidates among today's new signals, one row a rule: how many it named, how many are written down). signals: data/strategy_signals.json."""
    graded, rows, rules = {(r["n"], r["side"]): r for r in results["traded"]}, [], []
    for s in signals["rules"]:
        r = graded.get((s["n"], s["side"]))
        if not r or r["grade"] not in GOOD or not (r["net"] > 0 and r["ex"] > 0):
            continue
        new = [x for x in s["now"] if x["new"]]
        free = [x for x in new if not signals["stocks"][x["t"]]["held"]]
        for x in free[:PER_RULE]:                                  # the job sorts them by dollars traded
            q = signals["stocks"][x["t"]]
            grade, text, limits = of_rule(r, results["tried"])
            rel = lambda level: None if level is None or not q["p"] else level / q["p"] - 1
            rows.append({"as_of": signals["as_of"], "side": s["side"], "ticker": x["t"], "name": q["name"], "industry": q["industry"], "source": s["name"], "kind": "candidate", "n": s["n"], "stop": rel(x["stop"]), "target": rel(x["target"]),
                         "hold": s["hold"], "exit_date": x["out"], "close": q["p"], "dollars": q["dollars"], "grade": grade, "evidence": text, "limits": limits})
        rules.append({"n": s["n"], "side": s["side"], "name": s["name"], "rule": s["rule"], "grade": r["grade"], "named": len(new), "takeover": len(new) - len(free), "written": min(len(free), PER_RULE), "evidence": of_rule(r, results["tried"])[1], "limits": of_rule(r, results["tried"])[2], "hold": s["hold"],
                      "running": [{**{k: x[k] for k in ("t", "entry", "out", "so_far")}, "name": signals["stocks"][x["t"]]["name"]} for x in s["now"] if not x["new"] and not signals["stocks"][x["t"]]["held"]][:PER_RULE],
                      "running_all": sum(not x["new"] for x in s["now"])})
    return rows, rules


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
    if old is None or old.empty:
        return x.reset_index(drop=True)
    have = set(map(tuple, old[key].to_numpy()))
    x = x[[tuple(k) not in have for k in x[key].to_numpy()]]
    return pd.concat([old, x], ignore_index=True) if len(x) else old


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
