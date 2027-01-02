"""Which stocks are an opportunity at a close, and when two evenings speak of the same one. The one place where that is decided: the studies and the evening call the same two functions, so a past case and tonight's lead went through the same door.
What is known for both, and only that, decides. A report date is not in it: the dates of the past are those on which companies did report, which nobody knew before. A scheduled report is shown with a lead and makes its entry wait (readiness.py)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.alpha import board as B
from barstore.lab import execution as X

HOLDS, GAP, RECENT = (5, 10, 21, 42, 63), 5, 63          # GAP: sessions a thesis may be absent and still be the same one; RECENT: sessions that must be free of doubtful prices


def rows(z: pd.DataFrame, swing: np.ndarray, day: np.ndarray | None = None, doubt: np.ndarray | None = None, holds=HOLDS) -> pd.DataFrame:
    """Every category that fits every stock: i (row of z), side (1, -1), kind, h, yes, no (engines for and against), state (of its wave), near, hard, fits (two engines for, none against, enough known), open (may be traded: also its usual swing is known).
    z: one row a stock and day, as alpha/board.py wants it, with r_1, si, dollars, large_H and the wave states. day: the day of each row (None: one evening). doubt: a doubtful price lately. A stock that fits both ways on a day is taken on the side
    with more engines for it, and on neither when they are equal."""
    n, out = len(z), []
    doubt = np.zeros(n, bool) if doubt is None else np.asarray(doubt, bool)
    hard = X.availability(z["si"], z["dollars"]) == X.HARD
    known = np.asarray(swing, float) > 0                                                   # without a usual swing there is no stop, no target and no size
    lead = {}
    for s in (1, -1):
        yes, no = B.support(z, s)
        lead[s] = np.asarray(yes, int) - np.asarray(no, int)
        fits = B.candidate(z, s)
        some, parts = np.zeros(n, bool), []
        for h in holds:
            st = z[f"{B.WAVE[h]}_{'up' if s > 0 else 'dn'}_state"].to_numpy()
            near = B.near(z, s, st, swing)
            for k, v in B.kinds(z.assign(large=z[f"large_{h}"]), s, day).items():
                if h in v and v[h].any():
                    i = np.flatnonzero(v[h])
                    some[i] = True
                    parts.append(pd.DataFrame({"i": i, "side": s, "kind": k, "h": h, "yes": np.asarray(yes)[i], "no": np.asarray(no)[i], "state": st[i], "near": near[i], "hard": hard[i] & (s < 0), "fits": fits[i] & ~doubt[i], "swing": known[i]}))
        out.append((some, parts))
    both, take = out[0][0] & out[1][0], {}
    take[1], take[-1] = ~both | (lead[1] > lead[-1]), ~both | (lead[-1] > lead[1])
    q = [p[take[int(p["side"].iloc[0])][p["i"].to_numpy()]] for _, ps in out for p in ps]
    q = pd.concat(q, ignore_index=True) if q else pd.DataFrame(columns=["i", "side", "kind", "h", "yes", "no", "state", "near", "hard", "fits", "swing"])
    return q.assign(open=(q["fits"].astype(bool) & q["near"].astype(bool) & ~q["hard"].astype(bool) & q["swing"].astype(bool))).drop(columns="swing")


def same_thesis(first: int, seen: int, now: int, h: int) -> bool:
    """Is a thesis seen now still the one first seen in session `first` and last seen in session `seen`? It lasts for its holding time, and may be away for at most GAP sessions."""
    return now - seen <= GAP and now - first < h


def episodes(key: np.ndarray, t: np.ndarray, h: np.ndarray) -> np.ndarray:
    """For rows sorted by key and session: the session in which the opportunity of each row began. key: a number for stock, side, category and holding time."""
    out, k0, first, seen = np.empty(len(t), "int64"), -1, 0, 0
    K, S, H = key.tolist(), t.tolist(), h.tolist()
    for i in range(len(K)):
        if K[i] != k0 or not same_thesis(first, seen, S[i], H[i]):
            k0, first = K[i], S[i]
        seen = S[i]
        out[i] = first
    return out
