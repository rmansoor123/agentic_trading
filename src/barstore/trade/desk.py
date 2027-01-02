"""The portfolio side of the evening board: what the simulated accounts carry, and for every opportunity on the page five separate questions that must not be mixed up. Reads the book (trade/ledger.py), decides nothing."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from barstore.alpha import board as B
from barstore.trade import commit as C, ledger as LG, risk as K

QUESTIONS = {"setup": "Is it a good setup tonight?", "history": "Is the past evidence beyond luck?", "paper": "Can it be traded on paper?", "portfolio": "Does it suit the account?", "proven": "Has it paid since we began to write it down?"}
TOGETHER = ("buy", "short")                             # `buy all` holds the same buys again, so it is never added to these


def account_of(side: str, cls: str) -> str:
    """The account an opportunity is measured against: the one that may hold it."""
    return "short" if side == "short" else "buy" if cls in (B.PAPER, B.VALID) else "buy all"


def accounts(home, D, facts: pd.DataFrame, places: pd.DataFrame, past: pd.DataFrame | None) -> dict:
    """{name: {equity, x (positions), risk, from}} for every account, and `together`. facts: index ticker, sector, industry, dollars, vol_21, report. places: index ticker, momentum, size, swings, 0 to 1."""
    eq, held, ent, log = LG.equity(home), LG.holdings(home), LG.entries(home), LG.log(home)
    if not log:
        return {"r": None}
    last = log[-1]["as_of"]
    r, m, beta = K.moves(D.c.where(D.o.notna()), D.spy)
    out = {"r": r, "beta": beta, "as_of": last}
    sector, known = pd.Series(D.ind_sector, D.cols), D.c.where(D.o.notna())
    for a in LG.ACCOUNTS:
        e = eq[eq["account"] == a].sort_values("session")
        if e.empty:
            continue
        h = held[(held["account"] == a) & (held["known_on"] == last)]
        n = ent[(ent["account"] == a) & (ent["known_on"] == last) & ent["what"].eq("decided")]
        x, worth = K.positions(h, n, facts), float(e["equity"].iloc[-1])
        out[a] = {"equity": worth, "x": x, "risk": K.look(x, worth, r, m, beta, past, places), "from": K.explain(e, held[held["account"] == a], known, D.spy, beta, sector)}
    if all(a in out for a in TOGETHER):
        x = pd.concat([out[a]["x"] for a in TOGETHER], ignore_index=True)
        both = x["ticker"][x["ticker"].duplicated()].tolist()
        keep = [c for c in x if c not in ("value", "waiting")]
        x = x.groupby("ticker", as_index=False).agg({**{c: "first" for c in keep if c != "ticker"}, "value": "sum", "waiting": "sum"}) if len(x) else x
        worth = sum(out[a]["equity"] for a in TOGETHER)
        out["together"] = {"equity": worth, "x": x, "risk": K.look(x, worth, r, m, beta, past, places) | {"on_both_sides": both}, "from": None}
    return out


def page(desk: dict) -> dict:
    return {"accounts": {a: desk[a]["risk"] | {"from": desk[a]["from"]} for a in (*LG.ACCOUNTS, "together") if a in desk}, "limits": K.MOST, "as_of": desk.get("as_of"), "questions": QUESTIONS}


def done_with(home) -> dict[tuple[str, str], dict]:
    """{(account, opportunity): what the book did with it on its evening and why}."""
    e, out = LG.entries(home), {}
    for x in e[e["what"].isin(["decided", "passed over", "filled", "not filled"])].to_dict("records") if len(e) else []:
        out[(x["account"], x["id"])] = {"what": x["what"], "note": x["note"] or "", "shares": int(x["shares"]), "on": x["known_on"]}
    c = C.read(Path(home), "candidates")
    for x in c.to_dict("records") if c is not None else []:
        k = (x["account"], x["id"])
        out[k] = {"what": x["what"], "note": x["note"] or "", "shares": 0, "on": x["known_on"]} | out.get(k, {}) | {"place": int(x["place"])}
    return out


def questions(row: dict, e: dict | None, checks: list[dict], desk: dict, facts: pd.DataFrame, did: dict, hard: bool, doubt: bool, forward: dict | None, needed: int) -> dict:
    """Five answers for one opportunity, each {ok: yes, no or None (not known), text}. row: ticker, side, kind, h, class, ready, id."""
    a, t, side = account_of(row["side"], row["class"]), row["ticker"], 1 if row["side"] == "buy" else -1
    out = {"setup": {"ok": row["class"] != B.OBSERVE and row["ready"] == "ready", "text": "Two engines or more support it, none speaks against it, and the entry is open" if row["class"] != B.OBSERVE and row["ready"] == "ready" else "The engines do not agree enough" if row["class"] == B.OBSERVE else f"The engines support it, but its entry is not open: {row['ready']}"}}
    paid, behind = B.paid(e) if e else False, e and e["late"].get("ex") is not None and e["late"]["ex"] < 0
    out["history"] = {"ok": bool(paid and e.get("proven")) if e else None, "text": "No past cases were measured" if not e else "Past cases lost money after costs in at least one period" if not paid else "Past cases made money after costs in both periods" + (", beyond luck" if e.get("proven") else ", but it could be luck") + ("; since 2021 less than the average stock" if behind else "")}
    stop = [w for w, m in (("its entry is not open", row["ready"] != "ready"), ("its shares are probably hard to borrow", hard and side < 0), ("a recent price is doubtful", doubt), ("it is only an observation", row["class"] == B.OBSERVE)) if m]
    out["paper"] = {"ok": not stop, "text": "Yes, at the next open within its entry zone" if not stop else "Not now: " + "; ".join(stop)}
    fit = None
    if a in desk:
        k = desk[a]
        x = k["x"][k["x"]["ticker"] != t] if len(k["x"]) else k["x"]                              # without itself, if it is held or asked for already
        mine = len(x) != len(k["x"])
        base = k["risk"] if not mine else light(x, k["equity"], desk["r"], desk["beta"])
        f = facts.loc[t]
        fit = K.fit(t, side, LG.EACH * k["equity"], f["sector"], float(np.nan_to_num(f["vol_21"], nan=.03)), x, k["equity"], desk["r"], desk["beta"], base) | {"account": a, "held": mine, "book": did.get((a, row["id"]))}
    out["portfolio"] = {"ok": None if fit is None else fit["suits"], "text": "The accounts could not be read tonight" if fit is None else ("Yes, at 2% of the account" if fit["suits"] else "No. " + ". ".join(fit["why"]))}
    over, met = (forward or {}).get("over", 0) or 0, sum(c["ok"] for c in checks)
    out["proven"] = {"ok": False, "text": f"Not yet: {over} finished {'evening' if over == 1 else 'evenings'} of the 60 needed" + (f", {met} of {len(checks)} lines of the checklist met" if checks else "") + ". A person decides, never the program"}
    return {"answers": out, "fit": fit}


def light(x: pd.DataFrame, equity: float, r: pd.DataFrame, beta: pd.Series) -> dict:
    """Only what fit() needs of the risk of an account."""
    if x.empty:
        return {"volatility": 0.0, "beta": 0.0}
    w = x["value"].to_numpy(float) / equity
    return {"volatility": float(np.sqrt(max(w @ K._cov(x, r) @ w, 0))) * K.YEAR ** .5, "beta": float((w * beta.reindex(x["ticker"]).fillna(1.0).to_numpy()).sum())}
