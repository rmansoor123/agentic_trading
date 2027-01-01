"""Finding large moves early, in four steps that are judged one by one (docs/research/2027-01-01-phase-4-1-and-5-rules.md, part C).
  discovery      formation or ignition of the short or medium wave on that side, or a new 20-day closing extreme, within the last RECENT sessions
  qualification  the wave has travelled less than FAR of its units, and the stock is in the upper 40% for the potential of a large move
  ranking        the chance of a large move that way minus the chance of one the other way, learned year by year on the past
  readiness      within NEAR usual 5-day swings of its 20-day average"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.intel import lifecycle as W
from barstore.quant import study as Y

RECENT, FAR, POTENTIAL, NEAR, LISTS = 5, 2.0, 0.60, 1.5, (5, 10, 20, 50, 100)
TARGET, AGAINST = {5: 10, 10: 10, 21: 20, 42: 20, 63: 30}, {5: 5, 10: 5, 21: 10, 42: 10, 63: 10}      # percent: did the price get that far before going this much against it?
LIFE = [f"{c}_{u}_{k}" for c in ("short", "medium") for u in ("up", "dn") for k in ("stage", "size")]


def recent(flag: np.ndarray, sid: np.ndarray, session: np.ndarray, n: int = RECENT) -> np.ndarray:
    """True where the flag held today or on one of the n - 1 sessions before. Any order of rows."""
    o = np.lexsort((session, sid))
    at = pd.Series(np.where(flag[o], session[o], np.nan)).groupby(sid[o]).ffill().to_numpy()
    out = np.zeros(len(flag), bool)
    out[o] = session[o] - at < n                                         # NaN compares as False
    return out


def place(move: np.ndarray, day: np.ndarray | None = None) -> np.ndarray:
    """Places of the day for the potential of a large move, 0 to 1. One rule for the study and for every evening."""
    s = pd.Series(np.asarray(move, float))
    g = s.groupby(np.zeros(len(s), int) if day is None else day)
    return ((g.rank() - .5) / g.transform("count")).to_numpy()


def steps(z: pd.DataFrame, side: int, sid: np.ndarray, session: np.ndarray, potential: np.ndarray) -> dict[str, np.ndarray]:
    """Who is left after each step, without the ranking. z: LIFE, d_20, vol_21, r20 (1 new 20-day high, -1 new low). potential: place of the day, 0 to 1."""
    u = "up" if side > 0 else "dn"
    early = np.isin(z[f"short_{u}_stage"], (W.FORMATION, W.IGNITION)) | np.isin(z[f"medium_{u}_stage"], (W.FORMATION, W.IGNITION))
    found = recent(early | (z["r20"].to_numpy() == side), sid, session)
    young = (z[f"short_{u}_size"].fillna(0) < FAR).to_numpy() & (z[f"medium_{u}_size"].fillna(0) < FAR).to_numpy()
    fit = found & young & (potential >= POTENTIAL)
    near = (z["d_20"].abs() <= NEAR * z["vol_21"] * 5 ** .5).to_numpy()
    return {"discovery": found, "qualification": fit, "readiness": fit & near}


def first_to(z: pd.DataFrame, side: int, h: int) -> np.ndarray:
    """1 if the price got TARGET percent that way within h sessions before going AGAINST percent the other way, else 0. Both on one day counts as against it. z: up_k and dn_k, the session of the first touch (0: never)."""
    good, bad = (z[f"up_{TARGET[h]}"], z[f"dn_{AGAINST[h]}"]) if side > 0 else (z[f"dn_{TARGET[h]}"], z[f"up_{AGAINST[h]}"])
    a, b = good.to_numpy(float), bad.to_numpy(float)
    return ((a > 0) & (a <= h) & ((b == 0) | (b > a))).astype(float)


def share(D: Y.Days, pick: np.ndarray, hit: np.ndarray, hold: int) -> dict:
    """Of the picks, how many were right, day by day, in both periods."""
    m = pick & np.isfinite(hit)
    n = np.bincount(D.code[m], minlength=D.n)
    k = np.bincount(D.code[m], hit[m], minlength=D.n)
    daily = pd.Series(np.where(n > 0, k / np.maximum(n, 1), np.nan), D.names).dropna()
    return Y.split(daily, hold)


def lists(D: Y.Days, score: np.ndarray, among: np.ndarray, with_: np.ndarray, against: np.ndarray, k: int) -> dict:
    """The k best of a day by a score among some stocks: precision (share that made the large move), share that made one the other way, recall (share of all the day's large moves that were on the list)."""
    ok = among & np.isfinite(score)
    i = np.flatnonzero(ok)
    d = D.code[i]
    o = np.lexsort((i, -score[i], d))
    d, i = d[o], i[o]
    size = np.bincount(d, minlength=D.n)
    m = np.zeros(len(score), bool)
    m[i[np.arange(len(d)) - np.r_[0, np.cumsum(size)[:-1]][d] < k]] = True
    day, known, out = D.names[D.code], np.isfinite(with_), {}
    for p, a, b in Y.PERIODS:
        w = (day >= a) & (day <= b) & known
        q = m & w
        out[p] = {"picks": int(q.sum()), "right": round(float(with_[q].mean()), 5) if q.any() else None, "wrong_way": round(float(against[q].mean()), 5) if q.any() else None, "recall": round(float(with_[q].sum() / max(with_[w].sum(), 1)), 5),
                  "any": round(float(with_[w].mean()), 5)}
        out[p]["way"] = round(out[p]["right"] / max(out[p]["right"] + out[p]["wrong_way"], 1e-9), 4) if q.any() else None
    return out | {"mask": m}


def better(D: Y.Days, a: np.ndarray, b: np.ndarray, hit: np.ndarray, hold: int) -> dict:
    """Precision of list a minus that of list b, day by day, in both periods."""
    def daily(m):
        m = m & np.isfinite(hit)
        n = np.bincount(D.code[m], minlength=D.n)
        return np.where(n > 0, np.bincount(D.code[m], hit[m], minlength=D.n) / np.maximum(n, 1), np.nan)
    return Y.split(pd.Series(daily(a) - daily(b), D.names).dropna(), hold)
