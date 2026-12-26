"""Build an RK index: score the pool at a month's last close, pick N names, hold them for a month.

Weights decided at close t take effect at close t+1, so nothing in a day's return was known when
its weights were set. Between rebalances weights drift with prices, as in a published index.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.rk.pool import capped

SIZES = (27, 45, 99, 198, 279)
MAX_WEIGHT = 0.10
BUFFER = 1.5                     # a member stays while it ranks inside 1.5 x its seats
SCORES = ("momentum", "steady", "leader")
WEIGHTINGS = ("equal", "cap")


@dataclass(frozen=True)
class Recipe:
    score: str                   # SCORES
    weighting: str               # WEIGHTINGS
    sector_matched: bool

    @property
    def name(self) -> str:
        return f"{self.score}/{self.weighting}/{'sector-matched' if self.sector_matched else 'free'}"


RECIPES = [Recipe(s, w, m) for s in SCORES for w in WEIGHTINGS for m in (False, True)]


def scores_at(level: pd.DataFrame, ret: pd.DataFrame, pos: int, names: pd.Index,
              earnings: pd.Series | None = None) -> pd.DataFrame:
    """The three scores (0-1, higher leads) for `names` at row `pos`, from rows up to `pos`."""
    now, m1 = level[names].iloc[pos], level[names].iloc[pos - 21]
    m12, m6 = m1 / level[names].iloc[pos - 252] - 1, m1 / level[names].iloc[pos - 126] - 1
    vol = ret[names].iloc[pos - 251: pos + 1].std()
    high = now / level[names].iloc[pos - 251: pos + 1].max()

    def rank(x: pd.Series) -> pd.Series:
        return x.rank(pct=True)
    out = pd.DataFrame(index=names)
    out["momentum"] = (rank(m12) + rank(m6)) / 2
    out["steady"] = (rank(m12 / vol) + rank(m6 / vol)) / 2
    e = rank(earnings.reindex(names)).fillna(0.5) if earnings is not None else 0.5
    out["leader"] = (2 * out["steady"] + rank(high) + e) / 4
    return out


def seats(cap_by_sector: pd.Series, available: pd.Series, n: int) -> pd.Series:
    """Split n seats in proportion to each sector's market cap, never more than it has names."""
    share = cap_by_sector / cap_by_sector.sum() * n
    out = np.floor(share).clip(upper=available).astype(int)
    while out.sum() < min(n, int(available.sum())):
        room = (share - out).where(out < available)
        out[room.idxmax()] += 1
    return out


def pick(score: pd.Series, n: int, held: set[str]) -> list[str]:
    """The n best, except that a holding ranked inside BUFFER x n keeps its seat."""
    order = score.dropna().sort_values(ascending=False, kind="stable")
    stay = [t for t in order.index[:int(round(BUFFER * n))] if t in held][:n]
    new = [t for t in order.index if t not in set(stay)][:n - len(stay)]
    return stay + new


def choose(recipe: Recipe, score: pd.Series, cap: pd.Series, sector: pd.Series, n: int,
           held: set[str]) -> pd.Series:
    """Weights of one rebalance."""
    score = score.dropna()
    cap, sector = cap.reindex(score.index), sector.reindex(score.index).fillna("(none)")
    base = cap if recipe.weighting == "cap" else pd.Series(1.0, index=score.index)
    if not recipe.sector_matched:
        return capped(base[pick(score, n, held)], MAX_WEIGHT)
    by = cap.groupby(sector).sum()
    take = seats(by, sector.value_counts().reindex(by.index), n)
    parts = []
    for s, k in take[take > 0].items():
        names = pick(score[sector == s], int(k), held)
        w = base[names] / base[names].sum()
        parts.append(w * by[s])
    return capped(pd.concat(parts), MAX_WEIGHT)


def pool_weights(recipe: Recipe, cap: pd.Series) -> pd.Series:
    """The control: every pool stock, weighted the recipe's way."""
    return capped(cap if recipe.weighting == "cap" else pd.Series(1.0, index=cap.index), MAX_WEIGHT)


def index_returns(ret: pd.DataFrame, rebalances: dict[int, pd.Series]) -> pd.Series:
    """Daily index returns from {row of the deciding close: weights}. A day with no known
    return for a member counts as 0 for it."""
    rows = sorted(rebalances)
    out = []
    for i, r in enumerate(rows):
        w = rebalances[r]
        first, last = r + 2, (rows[i + 1] + 1 if i + 1 < len(rows) else len(ret) - 1)
        if first > last:
            continue
        x = ret.iloc[first: last + 1][w.index].fillna(0.0)
        value = (1.0 + x).cumprod().mul(w, axis=1).sum(axis=1)
        out.append(value / value.shift(1, fill_value=1.0) - 1.0)
    return pd.concat(out)
