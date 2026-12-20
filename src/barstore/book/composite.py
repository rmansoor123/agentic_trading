"""Which signals enter the book's composite score, and the score itself.

Selection reads the TRAIN period only: a signal's long-minus-short leg spread is judged
by the lab's own `judge()` at a near-pass bar (t >= 2.0). Orientation is the declared
one. The composite averages oriented ranks within groups, then groups equally, so no
single family carries more than one group's weight — and the reversal signals form their
own group, so they cannot dominate either.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.lab.legs import leg_series, signal_ranks
from barstore.lab.verdict import PassBar, judge

NEAR_PASS = PassBar(min_t=2.0)
SELECTION_HORIZONS = (2, 5)


@dataclass(frozen=True)
class Candidate:
    name: str
    column: str
    orientation: int
    family: str


def group_of(c: Candidate) -> str:
    return "reversal" if c.name.startswith("reversal_") else c.family


def spread_series(panel: pd.DataFrame, c: Candidate, horizon: int,
                  ranks: pd.Series | None = None) -> pd.Series:
    """Top fifth minus bottom fifth, each vs the ranked-set mean (the lab's legs)."""
    if ranks is None:
        ranks = signal_ranks(panel, c.column, c.orientation)
    legs = leg_series(panel, ranks, horizon)
    return (legs["long"] + legs["short"]).dropna()


def select(panel: pd.DataFrame, candidates: list[Candidate], regime: pd.Series,
           horizons=SELECTION_HORIZONS, bar: PassBar = NEAR_PASS) -> pd.DataFrame:
    """One row per candidate x horizon with the train verdict; `selected` is True on
    every row of a candidate that passes at any horizon. `panel` must already be the
    train slice."""
    rows = []
    for c in candidates:
        if c.column not in panel.columns:
            continue
        ranks = signal_ranks(panel, c.column, c.orientation)
        for h in horizons:
            v = judge(spread_series(panel, c, h, ranks), h, regime, bar)
            rows.append({"signal": c.name, "column": c.column, "orientation": c.orientation,
                         "family": c.family, "group": group_of(c), "horizon": h,
                         "n_dates": v.n_dates, "mean": v.mean, "t": v.t,
                         "positive_periods": v.positive_periods, "up_mean": v.up_mean,
                         "down_mean": v.down_mean, "passed": v.passed,
                         "reasons": "; ".join(v.reasons)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out.assign(selected=pd.Series(dtype=bool))
    out["selected"] = out.groupby("signal")["passed"].transform("any")
    return out


def selected_candidates(sel: pd.DataFrame) -> list[Candidate]:
    s = sel[sel["selected"]].drop_duplicates("signal")
    return [Candidate(r.signal, r.column, int(r.orientation), r.family)
            for r in s.itertuples()]


def composite(panel: pd.DataFrame, chosen: list[Candidate],
              min_group_share: float = 0.5, min_names: int = 20) -> pd.DataFrame:
    """Per row: one column per group (mean of its signals' oriented rank - 0.5) and
    `score`, the equal-weight mean of the groups present; NaN when fewer than
    `min_group_share` of the groups are present."""
    groups: dict[str, list[pd.Series]] = {}
    for c in chosen:
        r = signal_ranks(panel, c.column, c.orientation, min_names=min_names) - 0.5
        groups.setdefault(group_of(c), []).append(r)
    out = pd.DataFrame(index=panel.index)
    for g, parts in groups.items():
        out[f"g_{g}"] = pd.concat(parts, axis=1).mean(axis=1, skipna=True)
    gcols = [c for c in out.columns if c.startswith("g_")]
    if not gcols:
        out["score"] = np.nan
        return out
    present = out[gcols].notna().sum(axis=1)
    need = max(1, int(np.ceil(min_group_share * len(gcols))))
    out["score"] = out[gcols].mean(axis=1, skipna=True).where(present >= need)
    return out


def select_sided(panel: pd.DataFrame, candidates: list[Candidate], regime: pd.Series,
                 horizons=SELECTION_HORIZONS, bar: PassBar = NEAR_PASS) -> pd.DataFrame:
    """Replay v2: judge each candidate's long leg and short leg separately (train slice
    only). One row per candidate x leg x horizon; `selected` is True on every row of a
    (candidate, leg) that passes at any horizon."""
    rows = []
    for c in candidates:
        if c.column not in panel.columns:
            continue
        ranks = signal_ranks(panel, c.column, c.orientation)
        for h in horizons:
            legs = leg_series(panel, ranks, h)
            for leg in ("long", "short"):
                v = judge(legs[leg].dropna(), h, regime, bar)
                rows.append({"signal": c.name, "column": c.column,
                             "orientation": c.orientation, "family": c.family,
                             "group": group_of(c), "leg": leg, "horizon": h,
                             "n_dates": v.n_dates, "mean": v.mean, "t": v.t,
                             "positive_periods": v.positive_periods, "up_mean": v.up_mean,
                             "down_mean": v.down_mean, "passed": v.passed,
                             "reasons": "; ".join(v.reasons)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out.assign(selected=pd.Series(dtype=bool))
    out["selected"] = out.groupby(["signal", "leg"])["passed"].transform("any")
    return out


def selected_by_leg(sel: pd.DataFrame, leg: str) -> list[Candidate]:
    s = sel[(sel["leg"] == leg) & sel["selected"]].drop_duplicates("signal")
    return [Candidate(r.signal, r.column, int(r.orientation), r.family)
            for r in s.itertuples()]
