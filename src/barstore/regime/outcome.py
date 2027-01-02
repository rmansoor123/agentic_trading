"""What became of a wave: one unit up before three quarters of a unit down, within its time (rules of phase 8.1, part A 2). The same entry and the same order of events as trade/follow.py. A path that cannot be followed to an outcome gets none: it is never counted as a wave that failed."""
from __future__ import annotations

import numpy as np

from barstore.trade import follow as F, rules as R

TARGET, STOP, EXPIRED, LEFT, HALTED, UNRESOLVED, DOUBTFUL, MISSING, NOT_OVER, NOT_ENTERED = range(10)
WORDS = {TARGET: "target reached", STOP: "stop reached", EXPIRED: "expired: the whole time was seen and neither came", LEFT: "left the exchange before either came", HALTED: "halted, not traded again yet", UNRESOLVED: "no more prices and no proof why",
         DOUBTFUL: "a price that cannot be trusted came first", MISSING: "too many sessions without a price", NOT_OVER: "its time is not over", NOT_ENTERED: "could not be entered"}
RIGHT, WRONG = (TARGET,), (STOP, EXPIRED, LEFT)
UP, DOWN, SPARSE = 1.0, .75, .2                         # units; share of the sessions that may lack a price


def follow(W, t: np.ndarray, j: np.ndarray, h: int, sd: np.ndarray) -> dict[str, np.ndarray]:
    """how (code); up, dn, far: first session (1..h; 0 never) that reached one unit up, three quarters down, one unit down; best, worst: furthest in units; whole: the path was seen to its end, so that best, worst and `never` mean something; unpriced: sessions without a price."""
    t, j = np.asarray(t), np.asarray(j)
    O, H, L = (np.asarray(W[k]) for k in ("open", "high", "low"))
    T, n = W.T, len(t)
    x = F.enter(W, t, j, 1, h, "now")
    e, u = x["px"].astype(float), np.asarray(sd, float) * h ** .5
    on = (x["how"] == F.OPENED) & np.isfinite(u) & (u > 0)
    how = np.where(x["how"] == F.WAITING, NOT_OVER, NOT_ENTERED).astype("int8")
    how[on] = -1
    up, dn, far, gone = (np.zeros(n, "int16") for _ in range(4))
    best, worst = np.zeros(n, "float32"), np.zeros(n, "float32")
    clean = np.asarray(W["doubted"])
    base = clean[np.minimum(t + 2, T), j]
    bad = np.zeros(n, bool)                                                                   # a doubtful price has come: nothing after it counts
    with np.errstate(all="ignore"):
        for k in range(1, h + 1):
            d = np.minimum(t + k, T - 1)
            there = on & (t + k < T)
            bad |= there & (clean[d + 1, j] != base)
            go = there & ~bad
            o, a, b = (O[d, j] / e - 1) / u, (H[d, j] / e - 1) / u, (L[d, j] / e - 1) / u
            priced = go & np.isfinite(o)
            gone += go & ~np.isfinite(o)
            best, worst = np.where(priced, np.fmax(best, a), best), np.where(priced, np.fmin(worst, b), worst)
            far[priced & (far == 0) & (b <= -1)] = k
            open_ = how == -1
            hit, stop = priced & (a >= UP), priced & (b <= -DOWN)
            first = hit & (~stop | (o >= UP))                                                 # both on one day: the stop, unless the day opened beyond the target
            how[open_ & first], how[open_ & stop & ~first] = TARGET, STOP
            up[hit & (up == 0)], dn[stop & (dn == 0)] = k, k
    last = t + h
    over = on & (last < T)
    nxt = np.asarray(W["next_open"])[np.minimum(last, T), j]                                  # the first open from the last session on
    later = over & ~bad & (nxt < T)
    quiet = over & ~bad & (nxt >= T)                                                          # never traded again, up to now
    silent = T - 1 - np.asarray(W["ends"])[j]
    ended = quiet & (silent >= R.GONE)
    lost = np.asarray(W["lost"])[j]
    sparse = gone > SPARSE * h
    left = how == -1
    how[left] = np.select([~over, bad, ended & ~lost, ended & lost, quiet, sparse], [NOT_OVER, DOUBTFUL, LEFT, UNRESOLVED, HALTED, MISSING], EXPIRED)[left]
    how[on & ~over] = NOT_OVER                                                                # also when touched already: those that were not would be missing
    whole = (later & ~sparse) | (ended & ~lost)
    return {"how": how, "up": up, "dn": dn, "far": far, "best": best, "worst": worst, "whole": whole, "unpriced": gone}


def right(how: np.ndarray) -> np.ndarray:
    return np.where(np.isin(how, RIGHT), 1.0, np.where(np.isin(how, WRONG), 0.0, np.nan))
