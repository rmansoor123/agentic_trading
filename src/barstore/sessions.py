"""Which dates in the bar store are real trading sessions.

The vendor emits rows on days the US market was closed. 2026-09-07 was Labor Day and
47 tickers still reported — sub-penny prints, five with zero volume, and WILC at
$8,252 against a real price near $5. Twelve thousand names trade on a normal day.

Those 47 rows were enough to move `bars["date"].max()` forward a day, which is how
every downstream `as_of` is derived. The metrics table, the leads and the research
reports were therefore stamped with a date the market never opened, while carrying
Friday's prices.

The rule here is coverage, not a holiday calendar: a session is a date on which a
meaningful fraction of the universe printed a bar. That needs no extra vendor feed,
survives half-days (which have full breadth), and catches an outage or a truncated
download as readily as a holiday — all of which produce the same defect.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# A real session prints for most of the universe. Holidays produce a rounding error's
# worth of rows, so the two cases are separated by two orders of magnitude and the exact
# line hardly matters.
MIN_COVERAGE = 0.25

# The reference must be LOCAL. This store starts in 1962, when a few hundred tickers
# existed against twelve thousand today, so comparing every date to the present-day
# universe marks the first forty years of history as closed. A centred rolling median
# asks the only question that matters: did this date print like the dates around it?
_REFERENCE_WINDOW = 21


def session_coverage(bars: pd.DataFrame) -> pd.Series:
    """Per-date ticker count as a fraction of its LOCAL typical session."""
    counts = bars.groupby("date")["ticker"].nunique().sort_index()
    if counts.empty:
        return counts
    if len(counts) < _REFERENCE_WINDOW:
        return counts / counts.max()
    reference = (counts.rolling(_REFERENCE_WINDOW, center=True, min_periods=3)
                       .median())
    # A holiday sits inside the window it is compared against and drags the median
    # down slightly; with one closed day in twenty-one the effect is immaterial.
    return counts / reference.replace(0, np.nan)   # pd.NA would force object dtype


def is_session(bars: pd.DataFrame, date: str, min_coverage: float = MIN_COVERAGE) -> bool:
    cov = session_coverage(bars)
    return bool(date in cov.index and cov.loc[date] >= min_coverage)


def last_session(bars: pd.DataFrame, min_coverage: float = MIN_COVERAGE) -> str | None:
    """The most recent date with real breadth — the correct `as_of` for everything.

    Use this instead of `bars["date"].max()`, which trusts whatever the vendor last
    sent regardless of whether it represents a session.
    """
    cov = session_coverage(bars)
    real = cov[cov >= min_coverage]
    return str(real.index[-1]) if len(real) else None


def non_sessions(bars: pd.DataFrame, min_coverage: float = MIN_COVERAGE) -> pd.Series:
    """Dates present in the store that are not sessions, with their coverage."""
    cov = session_coverage(bars)
    return cov[cov < min_coverage]


def drop_non_sessions(bars: pd.DataFrame,
                      min_coverage: float = MIN_COVERAGE) -> pd.DataFrame:
    """Remove rows dated to a non-session. Returns a new frame."""
    bad = set(non_sessions(bars, min_coverage).index)
    return bars[~bars["date"].isin(bad)] if bad else bars
