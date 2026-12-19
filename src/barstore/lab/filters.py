"""A short leg with some names excluded — used to test whether leaving market leaders out
of the reversal shorts improves them (spec docs/superpowers/specs/2026-12-19-market-view-
design.md, C2). Same construction as legs.leg_series: the bottom fifth by rank, judged
against the mean of every ranked name that date (the benchmark is not filtered)."""
from __future__ import annotations

import pandas as pd


def filtered_short_leg(panel: pd.DataFrame, ranks: pd.Series, horizon: int,
                       exclude: pd.Series, quantile: float = 0.2) -> pd.Series:
    fwd = panel[f"w_fwd_{horizon}"].astype("float64")
    ok = ranks.notna() & fwd.notna()
    bench = fwd.where(ok).groupby(panel["date"]).transform("mean")
    bottom = ok & (ranks <= quantile) & ~exclude.fillna(False).astype(bool)
    return -(fwd - bench)[bottom].groupby(panel.loc[bottom, "date"]).mean().sort_index()


def leader_mask(panel: pd.DataFrame, dd_level: float = 0.95, rs_quantile: float = 0.9) -> pd.Series:
    """Leaders that day: within 5% of the 252-session high while SPY is in a 5%+ drawdown,
    or 63-session strength vs SPY in the top decile."""
    top_rs = panel["rs_spy_63"].groupby(panel["date"]).rank(pct=True) > rs_quantile
    return (panel["leader_dd"] >= dd_level) | top_rs
