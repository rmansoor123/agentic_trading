"""Long and short legs of a signal: how its top and bottom fifth did against the
average stock in the universe, date by date.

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


def leg_series(panel: pd.DataFrame, ranks: pd.Series, horizon: int,
               quantile: float = 0.2) -> pd.DataFrame:
    excess = (panel[f"w_fwd_{horizon}"] - panel[f"mkt_{horizon}"]).astype("float64")
    ok = ranks.notna() & excess.notna()
    top = ok & (ranks > 1 - quantile)
    bottom = ok & (ranks <= quantile)
    long = excess[top].groupby(panel.loc[top, "date"]).mean()
    short = -excess[bottom].groupby(panel.loc[bottom, "date"]).mean()
    return pd.DataFrame({"long": long, "short": short}).sort_index()
