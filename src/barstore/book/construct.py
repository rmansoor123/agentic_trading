"""Turn one day's composite scores into weights: 100 longs, 100 shorts, equal weight,
with a per-sector cap (unconstrained variant) or sector-proportional slots
(sector-neutral variant), plus the SPY weight that makes the book beta-neutral.

All functions work on many dates at once: `df` has columns date, ticker, score, sector,
beta, and the result is one row per held position (date, ticker, sector, beta, weight).
Replay v2 (spec addendum 2) may instead give each side its own score: columns
`score_long` (longs = highest) and `score_short` (shorts = lowest). A name picked on both
sides that way is held on neither — its evidence conflicts.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

N_PER_SIDE = 100
SECTOR_CAP = 25
# A 252-day beta from a stock with a bad print (unrecorded split) can read in the
# thousands and would set the SPY hedge to hundreds of times the book; clip it.
BETA_CLIP = (-1.0, 3.0)


def _side_col(df: pd.DataFrame, side: str) -> str:
    col = f"score_{side}"
    return col if col in df.columns else "score"


def _ranked(df: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in ("score", "score_long", "score_short") if c in df.columns]
    d = df[df[cols].notna().any(axis=1)].copy()
    d["sector"] = d["sector"].fillna("Unknown").replace("", "Unknown")
    return d


def _drop_conflicts(pos: pd.DataFrame) -> pd.DataFrame:
    both = pos.groupby(["date", "ticker"])["side"].transform("nunique") > 1
    return pos[~both]


def unconstrained(df: pd.DataFrame, n: int = N_PER_SIDE, sector_cap: int = SECTOR_CAP) -> pd.DataFrame:
    """Top `n` and bottom `n` by score with at most `sector_cap` names per sector per
    side — identical to walking down the ranking and skipping full sectors."""
    d = _ranked(df)
    out = []
    for side, asc in (("long", False), ("short", True)):
        col = _side_col(d, side)
        s = d[d[col].notna()].sort_values(["date", col, "ticker"], ascending=[True, asc, True])
        s = s[s.groupby(["date", "sector"]).cumcount() < sector_cap]
        s = s[s.groupby("date").cumcount() < n]
        out.append(s.assign(side=side))
    return _weigh(_drop_conflicts(pd.concat(out, ignore_index=True)))


def _allocate(counts: pd.Series, n: int) -> pd.Series:
    """Largest-remainder allocation of `n` slots by `counts` (one date)."""
    total = counts.sum()
    if total <= 0:
        return counts * 0
    exact = counts / total * n
    base = np.floor(exact).astype(int)
    rest = n - int(base.sum())
    if rest > 0:
        order = (exact - base).sort_values(ascending=False, kind="mergesort").index[:rest]
        base.loc[order] += 1
    # a sector cannot hold more than half its names on each side
    return np.minimum(base, counts // 2)


def sector_neutral(df: pd.DataFrame, n: int = N_PER_SIDE) -> pd.DataFrame:
    """Each sector gets the same number of long and short slots, in proportion to its
    share of the day's scored names; top / bottom within the sector."""
    d = _ranked(df)
    counts = d.groupby(["date", "sector"]).size()
    slots = counts.groupby(level="date", group_keys=False).apply(lambda c: _allocate(c, n))
    slots.name = "_slots"
    d = d.join(slots, on=["date", "sector"])
    out = []
    for side, asc in (("long", False), ("short", True)):
        col = _side_col(d, side)
        s = d[d[col].notna()].sort_values(["date", "sector", col, "ticker"],
                                          ascending=[True, True, asc, True])
        s = s[s.groupby(["date", "sector"]).cumcount() < s["_slots"]]
        out.append(s.assign(side=side))
    return _weigh(_drop_conflicts(pd.concat(out, ignore_index=True)).drop(columns="_slots"))


def _weigh(pos: pd.DataFrame) -> pd.DataFrame:
    """Equal weight within each side and date: longs sum to +1, shorts to -1."""
    k = pos.groupby(["date", "side"])["ticker"].transform("size")
    pos["weight"] = np.where(pos["side"] == "long", 1.0, -1.0) / k
    return pos[["date", "ticker", "sector", "beta", "side", "weight"]].reset_index(drop=True)


def industry_gate(df: pd.DataFrame, value: str = "ind_mom_6_1") -> pd.DataFrame:
    """Replay v2 gate: rank each stock's industry momentum within its sector per date.
    Longs only from the stronger half (percentile > 0.5), shorts only from the weaker
    half; no gate when the value is missing or the sector has fewer than two industries
    scored that day. Blanks `score_long` / `score_short` where the gate excludes a name."""
    d = df.copy()
    v = d[value].astype("float64")
    key = [d["date"], d["sector"].fillna("Unknown").replace("", "Unknown")]
    pct = v.groupby(key).rank(pct=True)
    n_ind = d["industry"].where(v.notna()).groupby(key).transform("nunique")
    gated = v.notna() & (n_ind >= 2)
    d.loc[gated & (pct <= 0.5), "score_long"] = np.nan
    d.loc[gated & (pct > 0.5), "score_short"] = np.nan
    return d


def hedge(pos: pd.DataFrame) -> pd.Series:
    """SPY weight per date that zeroes the book's beta (missing beta counts as 1;
    betas clipped to BETA_CLIP)."""
    b = pos["beta"].astype("float64").fillna(1.0).clip(*BETA_CLIP)
    return -(pos["weight"] * b).groupby(pos["date"]).sum()
