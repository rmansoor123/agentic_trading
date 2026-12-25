"""Splits the vendor dates on the wrong session.

The stored prices show which session a split took effect: its open jumps by the ratio. When the
recorded day shows no such jump and exactly one session close by does, the record is wrong, and
back-adjusting on it invents a huge one-day rise and fall."""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_RATIO, REACH, FITS, MISSING = 1.8, 5, 0.25, 0.6


def shown_on(bars: pd.DataFrame, ex_date: str, ratio: float) -> str | None:
    """The session whose open shows the split, when that is not `ex_date`; None when the record is
    right or the prices do not settle it. `bars`: one ticker's raw date/open/close, sorted."""
    size = abs(np.log(ratio))
    if size < np.log(MIN_RATIO):
        return None
    d, o, c = bars["date"].to_numpy(), bars["open"].to_numpy(dtype=float), bars["close"].to_numpy(dtype=float)
    k = int(np.searchsorted(d, ex_date))
    lo, hi = max(1, k - REACH), min(len(d), k + REACH + 1)
    if k < 1 or k >= len(d) or hi - lo < 3:
        return None
    with np.errstate(all="ignore"):
        left = np.abs(np.log(o[lo:hi] / c[lo - 1:hi - 1] * ratio))      # what the split leaves unexplained
    if not left[k - lo] > MISSING * size:
        return None
    fits = np.flatnonzero(left < FITS * size)
    return str(d[lo + fits[0]]) if len(fits) == 1 else None


def corrections(actions: pd.DataFrame, bars: pd.DataFrame) -> pd.DataFrame:
    """Rows of `actions` (their index) to move: ticker, value, ex_date, shows_on. A split already
    recorded on the right day as well is left alone: moving it would apply it twice."""
    s = actions[(actions["type"] == "split") & (actions["value"] > 0)]
    by = {t: g.sort_values("date") for t, g in bars[bars["ticker"].isin(set(s["ticker"]))].groupby("ticker")}
    have = set(zip(s["ticker"], s["ex_date"]))
    rows = {}
    for i, t, d, v in zip(s.index, s["ticker"], s["ex_date"], s["value"]):
        to = shown_on(by[t], d, float(v)) if t in by else None
        if to and (t, to) not in have:
            rows[i] = (t, float(v), d, to)
    return pd.DataFrame.from_dict(rows, orient="index", columns=["ticker", "value", "ex_date", "shows_on"])
