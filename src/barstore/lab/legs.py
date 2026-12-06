"""Long and short legs of a signal: how its top and bottom fifth did against the
average stock the signal could have picked, date by date.

The benchmark is the per-date mean forward return over the RANKED set — names with a
valid rank and a forward return that date — not the whole universe. A signal that
needs a year of history cannot pick a young listing, so a whole-universe benchmark
would score it against stocks it never saw (spec "universe mean"; intent kept: "the
average stock the signal could have picked").

Ranks are computed once per signal from what was known on the date — whether a name
later has a forward return (it may delist) must not change where it ranked.
"""
from __future__ import annotations

import pandas as pd


def signal_ranks(panel: pd.DataFrame, column: str, orientation: int,
                 min_names: int = 20) -> pd.Series:
    score = orientation * panel[column].astype("float64")
    valid = score.notna()
    counts = valid.groupby(panel["date"]).transform("sum")
    ranks = score.groupby(panel["date"]).rank(pct=True)
    return ranks.where(valid & (counts >= min_names))


def _legs(panel: pd.DataFrame, ranks: pd.Series, horizon: int, quantile: float):
    fwd = panel[f"w_fwd_{horizon}"].astype("float64")
    ok = ranks.notna() & fwd.notna()
    top = ok & (ranks > 1 - quantile)
    bottom = ok & (ranks <= quantile)
    return fwd, ok, top, bottom


def leg_series(panel: pd.DataFrame, ranks: pd.Series, horizon: int,
               quantile: float = 0.2) -> pd.DataFrame:
    fwd, ok, top, bottom = _legs(panel, ranks, horizon, quantile)
    bench = fwd.where(ok).groupby(panel["date"]).transform("mean")
    excess = fwd - bench
    long = excess[top].groupby(panel.loc[top, "date"]).mean()
    short = -excess[bottom].groupby(panel.loc[bottom, "date"]).mean()
    return pd.DataFrame({"long": long, "short": short}).sort_index()


def leg_vs_benchmark(panel: pd.DataFrame, ranks: pd.Series, horizon: int,
                     bench_fwd: pd.Series, quantile: float = 0.2) -> pd.DataFrame:
    """Each leg's mean forward return minus the benchmark's (SPY's) forward return over
    the same window — entering at the next open — per date. The short side is
    sign-flipped, so positive means the short beat shorting SPY."""
    fwd, _, top, bottom = _legs(panel, ranks, horizon, quantile)
    top_mean = fwd[top].groupby(panel.loc[top, "date"]).mean()
    bottom_mean = fwd[bottom].groupby(panel.loc[bottom, "date"]).mean()
    long = top_mean - bench_fwd.reindex(top_mean.index)
    short = bench_fwd.reindex(bottom_mean.index) - bottom_mean
    return pd.DataFrame({"long": long, "short": short}).sort_index()
