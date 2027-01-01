"""The forward test of the prediction layer: the only evidence here that nobody has looked at before. Every evening, before the next open and never again:
  scores/DAY.parquet   every stock that could be traded, with every score: the whole population, so that no candidate is ever lost
  picks.parquet        the 20 names each score would take, for each holding time and side: one cohort each, with its persona and its costs
  evenings.jsonl       one line an evening, also when the system abstains, with fingerprints of code, models, prices, and of the line before
  results.parquet      what each stock did over each holding time, written on the day it is first known, by the rule of the studies (opportunity/outcomes.py). Each stock settles by itself: one whose price record proves nothing yet is
                       written as unresolved and asked again every evening, and a later answer is added as the next version
  accounts.parquet     what each paper account was worth on each day, as first written (accounts are worked out from the kept scores; the first answer is kept, so that a later change shows)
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

HOLDS, TOP, ENOUGH = (5, 10, 21, 42, 63), 20, 20                               # ENOUGH: finished evenings before a cohort says anything
PLAIN = {"six_month": "Six-month return", "one_year_high": "Close to the one-year high", "strength": "63 days against its industry", "chance": "Chance"}
WORDS = {**{k: v[0] for k, v in Q.FAMILIES.items()}, "equal": "Five families, plain average", "ridge": "Learned weights", "logit": "Learned chance of leading", "wave": "Early waves", **PLAIN}
PERSONA = Y.PERSONA
LEARNED = ("ridge", "logit")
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
        for name, chance, x in (("ridge", False, M), ("logit", True, M), ("rose", True, MT), ("move", True, MT), ("worst", False, MT)):
            out[f"{name}_{h}"] = L.say(x, np.array(w[name]), chance)
    D = A.design(day.join(life).assign(date=as_of))
    e = day[["d_20", "vol_21"]].join(life).assign(r20=r20)
    sid, one = np.arange(len(e)), np.zeros(len(e), int)
    for h, w in book["waves"].items():
        up, dn, move = (L.say(D, np.array(w[k]), True) for k in ("up", "dn", "move"))
        place = V.place(move)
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
    return (f"{score}_{h}" if score in LEARNED else score), side


def cohorts(book: dict) -> list[tuple[str, int, int]]:
    return [(k, h, s) for k in WORDS for h in HOLDS for s in (1, -1) if not (k == "wave" and str(h) not in book["waves"])]


def picks(x: pd.DataFrame, as_of: str, book: dict, k: int = TOP, have_only: bool = False) -> pd.DataFrame:
    """The names each cohort takes tonight; fewer than k when fewer qualify. have_only: leave out a cohort whose score was not written down that evening."""
    out, one = [], X.one_way(x["dollars"], x["vol_21"])
    rate, hard = X.borrow_rate(x["si"], x["dollars"]), X.borrow_hard(x["si"], x["dollars"])
    there = np.array(X.WORDS)[X.availability(x["si"], x["dollars"])]
    for score, h, side in cohorts(book):
        c, sign = column(score, h, side)
        if have_only and c not in x:
            continue
        v = (sign * x[c].astype(float)).reset_index(drop=True).dropna().sort_values(ascending=False, kind="stable").index[:k]
        out.append(pd.DataFrame({"as_of": as_of, "score": score, "h": h, "side": "buy" if side > 0 else "short", "place": np.arange(1, len(v) + 1), "ticker": x.index[v], "persona": PERSONA[h], "cost": 2 * one[v] + (rate[v] * h / X.YEAR if side < 0 else 0.0),
                                 "cost_hard": 2 * one[v] + (hard[v] * h / X.YEAR if side < 0 else 0.0), "available": there[v] if side < 0 else ""}))
    return pd.concat(out, ignore_index=True)


def add(old: pd.DataFrame | None, new: pd.DataFrame, now: str) -> pd.DataFrame:
    """Adds an evening once; refuses one whose next open has passed."""
    if old is not None and len(old):                                    # a cohort added later to an evening still before its open is as good as the others
        key = [k for k in ("as_of", "score", "h", "side") if k in new]
        new = new[~pd.MultiIndex.from_frame(new[key]).isin(pd.MultiIndex.from_frame(old[key]))]
    if any(now >= opens_at(d) for d in new["as_of"].unique()):
        raise ValueError("written after the open it would trade at")
    return new.reset_index(drop=True) if old is None or old.empty else pd.concat([old, new], ignore_index=True) if len(new) else old


COLUMNS = ["as_of", "ticker", "h", "ret", "avg", "state", "known_on", "version"]
OPEN = (O.DOUBT, O.GAP, O.LOST)                                        # no result, or not yet


def latest(res: pd.DataFrame | None) -> pd.DataFrame:
    """The last version of every result."""
    if res is None or res.empty:
        return pd.DataFrame(columns=COLUMNS)
    res = res if "version" in res else res.assign(version=1)
    return res.sort_values("version", kind="stable").drop_duplicates(["as_of", "ticker", "h"], keep="last")


def unsettled(rows: pd.DataFrame, res: pd.DataFrame | None) -> list[str]:
    """The evenings with a stock that has no final result yet for one of the holding times. rows: as_of, ticker."""
    x = latest(res)
    done = x[x["state"].isin(O.FINAL)].groupby(["as_of", "ticker"]).size() if len(x) else pd.Series(dtype=int)
    n = rows.drop_duplicates(["as_of", "ticker"]).set_index(["as_of", "ticker"]).index
    have = done.reindex(n).fillna(0).to_numpy()
    return sorted(set(n.get_level_values(0)[have < len(HOLDS)]))


def results(D, rows: pd.DataFrame, old: pd.DataFrame | None, today: str) -> pd.DataFrame:
    """as_of, ticker, h, ret, avg (against the average stock of the evening), state, known_on, version. Each stock and holding time by itself. A usable result is never written again; an unresolved one is asked again, and its answer is added as
    the next version. rows: as_of, ticker of every stock of every evening that is not settled yet (whole evenings: the average needs all). D ends today, with D.doubted and D.lost (intel/forward.py trust)."""
    day = {d: i for i, d in enumerate(D.I)}
    old = None if old is None or old.empty else old if "version" in old else old.assign(version=1)
    r = rows[rows["as_of"].isin(day)].reset_index(drop=True)
    if r.empty:
        return old if old is not None else pd.DataFrame(columns=COLUMNS)
    gone = ~r["ticker"].isin(D.pos)                                       # no prices under this symbol any more: nothing can be said
    q = r[~gone].reset_index(drop=True)
    t, j = q["as_of"].map(day).to_numpy(int), q["ticker"].map(D.pos).to_numpy(int)
    w = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy()}
    w["later"] = O.next_open(w["open"])
    bad = np.diff(D.doubted, axis=0) > 0 if getattr(D, "doubted", None) is not None else None
    f = O.follow(w, t, j, {k: np.asarray(D.spy_bars[k]).ravel() for k in ("open", "close")}, bad, None, HOLDS, getattr(D, "lost", None))
    O.against(f, t, {"avg": (np.zeros(len(t), int), 20)}, HOLDS)
    O.believed(f, HOLDS)
    out = [pd.DataFrame({"as_of": q["as_of"], "ticker": q["ticker"], "h": h, "ret": f[f"ret_{h}"], "avg": f[f"avg_{h}"], "state": f[f"state_{h}"]})[f[f"state_{h}"] != O.PENDING] for h in HOLDS]
    out += [r[gone].assign(h=h, ret=np.nan, avg=np.nan, state=O.LOST)[r[gone]["as_of"].map(day).to_numpy(int) + h < len(D.I)] for h in HOLDS] if gone.any() else []
    new = pd.concat(out, ignore_index=True).assign(known_on=today, version=1)
    new = new[new["as_of"].map(day).to_numpy(int) + new["h"].to_numpy(int) < len(D.I)]                  # before its time is over the average of the evening would still move
    if old is None:
        return new.reset_index(drop=True)
    key = ["as_of", "ticker", "h"]
    last = latest(old).set_index(key)
    k = pd.MultiIndex.from_frame(new[key])
    had = last.reindex(k)
    first = ~k.isin(last.index)
    better = ~first & had["state"].isin(OPEN).to_numpy() & new["state"].isin(O.FINAL).to_numpy()
    add_ = new[first | better].assign(version=np.where(first, 1, had["version"].fillna(0).to_numpy(float) + 1)[first | better].astype(int))
    return pd.concat([old, add_], ignore_index=True) if len(add_) else old


def judge(picks_: pd.DataFrame, res: pd.DataFrame, sessions: list[str]) -> list[dict]:
    """One line a cohort: how many evenings, how many over, what became of the picks, and, from ENOUGH finished evenings on, what they made next to the average stock. Nothing is said before.
    settling: the time is over and the answer is still to come; unresolved: the price record proves nothing so far. Neither is in an average, and neither is hidden."""
    at, last = {d: i for i, d in enumerate(sessions)}, len(sessions) - 1
    res = latest(res)
    if len(res):                                                          # whatever a file says, a doubtful record is not a trade
        res = res.assign(**{c: res[c].where(res["state"].isin(O.USABLE)) for c in ("ret", "avg")})
    p = picks_.assign(over=picks_["as_of"].map(at) + picks_["h"] <= last).merge(res, on=["as_of", "ticker", "h"], how="left") if len(res) else picks_.assign(over=False, ret=np.nan, avg=np.nan, state=np.nan)
    out = []
    for (score, h, side), g in p.groupby(["score", "h", "side"], sort=False):
        s, q = (1 if side == "buy" else -1), g[g["over"]]
        ok = q[q["ret"].notna()]
        r = {"score": score, "h": int(h), "side": side, "persona": PERSONA[h], "evenings": int(g["as_of"].nunique()), "over": int(q["as_of"].nunique()), "picks": len(g), "waiting": int((~g["over"]).sum()), "done": len(ok),
             "not_filled": int(q["state"].eq(O.NO_OPEN).sum()), "settling": int(q["state"].isna().sum()), "unresolved": int((q["state"].notna() & q["ret"].isna() & q["state"].ne(O.NO_OPEN)).sum())}
        if r["over"] >= ENOUGH and len(ok):
            net = s * ok["ret"] - ok["cost"]
            up, down = float(net[net > 0].sum()), float(-net[net < 0].sum())
            r |= {"net": round(float(net.mean()), 5), "net_hard": round(float((s * ok["ret"] - ok["cost_hard"]).mean()), 5), "ex": round(float((s * ok["avg"] - ok["cost"]).mean()), 5), "right": round(float((s * ok["avg"] > 0).mean()), 4), "won": round(float((net > 0).mean()), 4),
                  "factor": round(up / down, 2) if down > 0 else None, "by_evening": Y.sure(net, ok["as_of"], int(h))}
        out.append(r)
    return out


def two_scores(s: pd.DataFrame, score: str, h: int) -> tuple[pd.Series, pd.Series | None]:
    """(the order for buys, the order for shorts) of an account. Only the waves have two: a stock that qualified upwards says nothing about being sold short. None: the same order from its other end."""
    if score == "wave":
        return s[f"wave_{h}_buy"].astype(float), s[f"wave_{h}_short"].astype(float)
    return s[column(score, h, 1)[0]].astype(float), None


def first_written(old: pd.DataFrame | None, curves: dict[str, pd.Series], now: str, versions: str) -> tuple[pd.DataFrame, int]:
    """(one line for each account and day with the equity as first worked out, how many of them are worked out otherwise today). curves: account -> equity by day."""
    new = pd.concat([pd.DataFrame({"account": k, "day": v.index, "equity": v.to_numpy(float)}) for k, v in curves.items()], ignore_index=True) if curves else pd.DataFrame(columns=["account", "day", "equity"])
    new = new.assign(recorded_at=now, code=versions)
    if old is None or old.empty:
        return new, 0
    m = old.merge(new, on=["account", "day"], how="inner", suffixes=("", "_now"))
    moved = int(((m["equity_now"] / m["equity"] - 1).abs() > 1e-4).sum())
    have = pd.MultiIndex.from_frame(old[["account", "day"]])
    return pd.concat([old, new[~pd.MultiIndex.from_frame(new[["account", "day"]]).isin(have)]], ignore_index=True), moved
