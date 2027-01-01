"""The forward test of the prediction layer: the only evidence here that nobody has looked at before. Every evening, before the next open and never again:
  scores/DAY.parquet   every stock that could be traded, with every score: the whole population, so that no candidate is ever lost
  picks.parquet        the 20 names each score would take, for each holding time and side: one cohort each, with its persona and its costs
  evenings.jsonl       one line an evening, also when the system abstains, with fingerprints of code, models, prices, and of the line before
  results.parquet      what each stock did over each holding time, written on the day it is first known, by the rule of the studies (opportunity/outcomes.py)
A cohort is judged only on evenings whose whole holding time is over."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.intel import answers as A
from barstore.lab import execution as X
from barstore.opportunity import outcomes as O
from barstore.opportunity.journal import opens_at
from barstore.quant import factors as Q, model as L, study as Y, waves as V

HOLDS, TOP, ENOUGH = (5, 21, 63), 20, 20                               # ENOUGH: finished evenings before a cohort says anything
PLAIN = {"six_month": "Six-month return", "one_year_high": "Close to the one-year high", "strength": "63 days against its industry", "chance": "Chance"}
WORDS = {**{k: v[0] for k, v in Q.FAMILIES.items()}, "equal": "Five families, plain average", "ridge": "Learned weights", "wave": "Early waves", **PLAIN}
PERSONA = {5: "swing", 21: "momentum", 63: "position"}
CODE = ("quant/factors.py", "quant/model.py", "quant/waves.py", "quant/forward.py", "lab/execution.py", "opportunity/features.py", "opportunity/outcomes.py", "intel/lifecycle.py")


def shipped() -> dict:
    f = Path(__file__).with_name("models.json")
    return json.loads(f.read_text()) if f.exists() else {}


def scores(day: pd.DataFrame, own: pd.DataFrame, life: pd.DataFrame, r20: pd.Series, seen: pd.DataFrame | None, as_of: str, book: dict) -> pd.DataFrame:
    """One row a stock, higher is better for a buy. day: the evening's facts by ticker; own: factors.OWN by ticker; life: waves.LIFE and answers.EXTRA; r20: 1 new 20-day high, -1 new low;
    seen: for each ticker, `buy` and `short`: a wave was discovered on one of the four sessions before."""
    z = day.join(own).assign(date=as_of)
    p = Q.places(z)
    f = Q.families(p)
    out = pd.concat([day[["dollars", "vol_21", "si", "sector"]], own[["beta"]], f], axis=1)
    M, MT = p[list(Q.INPUTS)].to_numpy("float32"), np.hstack([p[list(Q.INPUTS)].to_numpy("float32"), Q.tide(z)])
    for h, w in book["models"].items():
        for name, chance, x in (("ridge", False, M), ("rose", True, MT), ("move", True, MT), ("worst", False, MT)):
            out[f"{name}_{h}"] = L.say(x, np.array(w[name]), chance)
    D = A.design(day.join(life).assign(date=as_of))
    e = day[["d_20", "vol_21"]].join(life).assign(r20=r20)
    sid, one = np.arange(len(e)), np.zeros(len(e), int)
    for h, w in book["waves"].items():
        up, dn, move = (L.say(D, np.array(w[k]), True) for k in ("up", "dn", "move"))
        place = pd.Series(move).rank(pct=True).to_numpy()
        for side, word in ((1, "buy"), (-1, "short")):
            s = V.steps(e, side, sid, one, place)
            found = s["discovery"] | (seen[word].reindex(day.index, fill_value=False).to_numpy(bool) if seen is not None else False)
            u = "up" if side > 0 else "dn"
            fit = found & (e[f"short_{u}_size"].fillna(0) < V.FAR).to_numpy() & (e[f"medium_{u}_size"].fillna(0) < V.FAR).to_numpy() & (place >= V.POTENTIAL)
            out[f"wave_{h}_{word}"] = np.where(fit, side * (up - dn), np.nan)
            out[f"found_{word}"], out[f"ready_{h}_{word}"] = found, fit & (e["d_20"].abs() <= V.NEAR * e["vol_21"] * 5 ** .5).to_numpy()
        out[f"up_{h}"], out[f"dn_{h}"] = up, dn
    out["six_month"], out["one_year_high"], out["strength"] = day["r_126"], day["hi_252"], day["own_63"]
    out["chance"] = np.random.default_rng(int(hashlib.sha256(as_of.encode()).hexdigest()[:8], 16)).random(len(out))
    return out


def column(score: str, h: int, side: int) -> tuple[str, int]:
    """(the column of a cohort, the sign that puts its best first)."""
    if score == "wave":
        return f"wave_{h}_{'buy' if side > 0 else 'short'}", 1
    return (f"ridge_{h}" if score == "ridge" else score), side


def cohorts(book: dict) -> list[tuple[str, int, int]]:
    return [(k, h, s) for k in WORDS for h in HOLDS for s in (1, -1) if not (k == "wave" and str(h) not in book["waves"])]


def picks(x: pd.DataFrame, as_of: str, book: dict, k: int = TOP) -> pd.DataFrame:
    """The names each cohort takes tonight; fewer than k when fewer qualify."""
    out, one = [], X.one_way(x["dollars"], x["vol_21"])
    rate, hard = X.borrow_rate(x["si"], x["dollars"]), X.borrow_hard(x["si"], x["dollars"])
    there = np.array(X.WORDS)[X.availability(x["si"], x["dollars"])]
    for score, h, side in cohorts(book):
        c, sign = column(score, h, side)
        v = (sign * x[c].astype(float)).reset_index(drop=True).dropna().sort_values(ascending=False, kind="stable").index[:k]
        out.append(pd.DataFrame({"as_of": as_of, "score": score, "h": h, "side": "buy" if side > 0 else "short", "place": np.arange(1, len(v) + 1), "ticker": x.index[v], "persona": PERSONA[h], "cost": 2 * one[v] + (rate[v] * h / X.YEAR if side < 0 else 0.0),
                                 "cost_hard": 2 * one[v] + (hard[v] * h / X.YEAR if side < 0 else 0.0), "available": there[v] if side < 0 else ""}))
    return pd.concat(out, ignore_index=True)


def add(old: pd.DataFrame | None, new: pd.DataFrame, now: str) -> pd.DataFrame:
    """Adds an evening once; refuses one whose next open has passed."""
    if old is not None and len(old):
        new = new[~new["as_of"].isin(set(old["as_of"]))]
    if any(now >= opens_at(d) for d in new["as_of"].unique()):
        raise ValueError("written after the open it would trade at")
    return new.reset_index(drop=True) if old is None or old.empty else pd.concat([old, new], ignore_index=True) if len(new) else old


def results(D, rows: pd.DataFrame, old: pd.DataFrame | None, today: str) -> pd.DataFrame:
    """as_of, ticker, h, ret, avg (against the average stock of the evening), state, known_on. A known result is never written again. rows: as_of, ticker of every stock of every evening not finished yet. D ends today, with
    D.doubted and D.lost (intel/forward.py trust)."""
    day = {d: i for i, d in enumerate(D.I)}
    r = rows[rows["as_of"].isin(day)].reset_index(drop=True)
    if r.empty:
        return old if old is not None else pd.DataFrame(columns=["as_of", "ticker", "h", "ret", "avg", "state", "known_on"])
    gone = ~r["ticker"].isin(D.pos)                                       # no prices under this symbol any more: nothing can be said
    q = r[~gone].reset_index(drop=True)
    t, j = q["as_of"].map(day).to_numpy(int), q["ticker"].map(D.pos).to_numpy(int)
    w = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy()}
    w["later"] = O.next_open(w["open"])
    bad = np.diff(D.doubted, axis=0) > 0 if getattr(D, "doubted", None) is not None else None
    f = O.follow(w, t, j, {k: np.asarray(D.spy_bars[k]).ravel() for k in ("open", "close")}, bad, None, HOLDS, getattr(D, "lost", None))
    O.against(f, t, {"avg": (np.zeros(len(t), int), 20)}, HOLDS)
    out = [pd.DataFrame({"as_of": q["as_of"], "ticker": q["ticker"], "h": h, "ret": f[f"ret_{h}"], "avg": f[f"avg_{h}"], "state": f[f"state_{h}"]})[f[f"state_{h}"] != O.PENDING] for h in HOLDS]
    out += [r[gone].assign(h=h, ret=np.nan, avg=np.nan, state=O.LOST)[r[gone]["as_of"].map(day).to_numpy(int) + h < len(D.I)] for h in HOLDS] if gone.any() else []
    new = pd.concat(out, ignore_index=True).assign(known_on=today)
    # an evening is written down for a holding time once all of it is known except what never will be; until then the average of the evening would still move
    whole = new["as_of"].map(day).to_numpy(int) + new["h"].to_numpy(int) < len(D.I)
    new = new[whole]
    if old is None or old.empty:
        return new.reset_index(drop=True)
    have = pd.MultiIndex.from_frame(old[["as_of", "ticker", "h"]])
    return pd.concat([old, new[~pd.MultiIndex.from_frame(new[["as_of", "ticker", "h"]]).isin(have)]], ignore_index=True)


def judge(picks_: pd.DataFrame, res: pd.DataFrame, sessions: list[str]) -> list[dict]:
    """One line a cohort: how many evenings, how many over, what became of the picks, and, from ENOUGH finished evenings on, what they made next to the average stock. Nothing is said before."""
    at, last = {d: i for i, d in enumerate(sessions)}, len(sessions) - 1
    p = picks_.assign(over=picks_["as_of"].map(at) + picks_["h"] <= last).merge(res, on=["as_of", "ticker", "h"], how="left") if len(res) else picks_.assign(over=False, ret=np.nan, avg=np.nan, state=np.nan)
    out = []
    for (score, h, side), g in p.groupby(["score", "h", "side"], sort=False):
        s, q = (1 if side == "buy" else -1), g[g["over"]]
        ok = q[q["ret"].notna()]
        r = {"score": score, "h": int(h), "side": side, "persona": PERSONA[h], "evenings": int(g["as_of"].nunique()), "over": int(q["as_of"].nunique()), "picks": len(g), "waiting": int((~g["over"]).sum()), "done": len(ok),
             "not_filled": int(q["state"].eq(O.NO_OPEN).sum()), "unresolved": int((q["ret"].isna() & ~q["state"].eq(O.NO_OPEN)).sum())}
        if r["over"] >= ENOUGH:
            net = s * ok["ret"] - ok["cost"]
            r |= {"net": round(float(net.mean()), 5), "net_hard": round(float((s * ok["ret"] - ok["cost_hard"]).mean()), 5), "ex": round(float((s * ok["avg"] - ok["cost"]).mean()), 5), "right": round(float((s * ok["avg"] > 0).mean()), 4), "won": round(float((net > 0).mean()), 4),
                  "by_evening": Y.sure(net, ok["as_of"], int(h))}
        out.append(r)
    return out
