"""Where a sector or an industry stands among the others, and where it is heading."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.intel import market as M

STATES = ("unclear", "recovery", "emerging leadership", "accelerating", "established", "deteriorating", "emerging weakness", "lagging")
UNCLEAR, RECOVERY, EMERGING, ACCELERATING, ESTABLISHED, DETERIORATING, WEAKENING, LAGGING = range(8)
GOOD, WEAK, LEADING = (RECOVERY, EMERGING, ACCELERATING, ESTABLISHED), (LAGGING, WEAKENING, DETERIORATING), (ACCELERATING, ESTABLISHED)
WORDS = {"recovery": "Among the weakest for three months, ahead over the last one, more stocks joining", "emerging leadership": "In the middle for three months, among the strongest over the last one, more stocks joining", "accelerating": "Among the strongest, and faster than before",
         "established": "Among the strongest for three months, still ahead", "deteriorating": "Among the strongest for three months, behind over the last one", "emerging weakness": "In the middle for three months, among the weakest over the last one, fewer stocks holding up", "lagging": "Among the weakest, still behind", "unclear": "No clear direction"}


def states(close: pd.DataFrame, ok: pd.DataFrame, label: np.ndarray, spy: pd.Series) -> dict[str, pd.DataFrame]:
    """{state (code), ahead_21, ahead_63, above, was, n, apart (moved against the S&P 500 over 21 sessions)}, sessions x groups. close: NaN where not traded; ok: who counts; label: group of each stock."""
    g = M.groups(close, ok, label)
    a, b = g["ahead_21"], g["ahead_63"]
    there = a.notna() & b.notna() & g["was"].notna()
    place = lambda x: (x.where(there).rank(axis=1) - .5).div(there.sum(axis=1), axis=0)
    p21, p63, rise, fall = place(a), place(b), g["above"] > g["was"], g["above"] < g["was"]
    top, low = lambda p: p >= 2 / 3, lambda p: p < 1 / 3
    mid = (p63 >= 1 / 3) & (p63 < 2 / 3)
    s = np.select([x.to_numpy() for x in (~there, low(p63) & (a > 0) & rise, mid & top(p21) & rise, top(p63) & top(p21) & (a > b / 3), top(p63) & (a > 0), top(p63) & (a <= 0), mid & low(p21) & fall, low(p63) & (a <= 0))],
                  [UNCLEAR, RECOVERY, EMERGING, ACCELERATING, ESTABLISHED, DETERIORATING, WEAKENING, LAGGING], UNCLEAR)
    known = ok & close.notna()
    all_21 = close.pct_change(21, fill_method=None).where(known).clip(-.95, 3).mean(axis=1)
    own, m = a.add(all_21, axis=0), spy / spy.shift(21) - 1
    apart = own.mul(np.sign(m), axis=0) < 0
    return {"state": pd.DataFrame(s.astype("int8"), close.index, a.columns), "place_21": p21, "place_63": p63, "apart": apart & there, **{k: g[k] for k in ("ahead_21", "ahead_63", "above", "was", "n")}}


def of_stocks(ind: dict, sec: dict, industry: np.ndarray, sector: np.ndarray, key: str = "state") -> np.ndarray:
    """Sessions x stocks: the value of each stock's industry, or of its sector where the industry has too few members."""
    def wide(g, label):
        col = g[key].columns.get_indexer(label)
        x, n = g[key].to_numpy()[:, col], g["ahead_63"].notna().to_numpy()[:, col]
        return x, n & (col >= 0)
    (a, have), (b, there) = wide(ind, industry), wide(sec, sector)
    none = 0 if key == "state" else np.nan
    return np.where(have, a, np.where(there, b, none))


def turned(state: np.ndarray, within: int = 21) -> np.ndarray:
    """First session in `within` on which a group is in recovery or emerging leadership."""
    return first(np.isin(state, (RECOVERY, EMERGING)), within)


def first(sign: np.ndarray, within: int = 21) -> np.ndarray:
    """True on a session with the sign when none of the `within - 1` sessions before had it, and the session before is known."""
    k = np.vstack([np.zeros((1, *sign.shape[1:]), "i4"), np.cumsum(sign, 0, dtype="i4")])
    i = np.arange(len(sign))
    return sign & (k[i] - k[np.maximum(i - within + 1, 0)] == 0) & (i >= 1).reshape(-1, *[1] * (sign.ndim - 1))
