"""Round two: start from the giants at their market weights, leave out likely losers, lean to leaders.

Spec: docs/superpowers/specs/2026-12-24-rk-indices-round-two-design.md. Uses round one's timing,
buffer, 10% limit and index arithmetic (barstore.rk.index).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from barstore.rk import index as X
from barstore.rk.pool import capped

LOSER_SHARE = 0.20
TILTS = ("none", "mild", "strong", "graded")
POWER = {"none": 0.0, "mild": 1.0, "strong": 2.0}
GRADED = {27: 2.0, 45: 1.75, 99: 1.5, 198: 1.25, 279: 1.0}


@dataclass(frozen=True)
class Recipe:
    tilt: str                    # TILTS
    drop_losers: bool
    sector_matched: bool

    @property
    def name(self) -> str:
        return (f"{self.tilt}/{'drop-losers' if self.drop_losers else 'keep-all'}/"
                f"{'sector-matched' if self.sector_matched else 'free'}")

    @property
    def is_control(self) -> bool:
        return self.tilt == "none" and not self.drop_losers

    @property
    def control(self) -> "Recipe":
        """The same index with no picking: the N largest companies."""
        return Recipe("none", False, self.sector_matched)

    def power(self, n: int) -> float:
        return GRADED[n] if self.tilt == "graded" else POWER[self.tilt]


RECIPES = [Recipe(t, d, m) for t in TILTS for d in (False, True) for m in (False, True)]


def loser_score(level: pd.DataFrame, ret: pd.DataFrame, pos: int, names: pd.Index,
                earnings: pd.Series | None = None) -> pd.Series:
    """0-1, higher is worse: weak 12-1 month return, weak latest earnings (neutral where unknown)
    and a spike in the last 21 sessions large for the stock (the lab's short evidence)."""
    m12 = level[names].iloc[pos - 21] / level[names].iloc[pos - 252] - 1
    vol = ret[names].iloc[pos - 251: pos + 1].std()
    spike = ret[names].iloc[pos - 20: pos + 1].max() / vol
    e = (1 - earnings.reindex(names).rank(pct=True)).fillna(0.5) if earnings is not None else 0.5
    return (m12.rank(pct=True, ascending=False) + e + spike.rank(pct=True)) / 3


def choose(recipe: Recipe, leader: pd.Series, loser: pd.Series, cap: pd.Series, sector: pd.Series,
           n: int, held: set[str]) -> pd.Series:
    """Weights of one rebalance: market cap x (0.5 + leader rank) ^ power, the n largest of those."""
    leader = leader.rank(pct=True).fillna(0.5)
    size = cap * (0.5 + leader) ** recipe.power(n)
    if recipe.drop_losers:
        size = size[loser.rank(pct=True).fillna(0.5) <= 1 - LOSER_SHARE]
    if not recipe.sector_matched:
        return capped(size[X.pick(size, n, held)], X.MAX_WEIGHT)
    sector = sector.reindex(cap.index).fillna("(none)")
    by = cap.groupby(sector).sum()
    own = sector[size.index]
    take = X.seats(by, own.value_counts().reindex(by.index).fillna(0), n)
    parts = []
    for s, k in take[take > 0].items():
        x = size[own == s]
        x = x[X.pick(x, int(k), held)]
        parts.append(x / x.sum() * by[s])
    return capped(pd.concat(parts), X.MAX_WEIGHT)
