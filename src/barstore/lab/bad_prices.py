"""Prices that cannot be believed: a split recorded on the wrong day, or a bar with no trading.

Only the data's own evidence counts. A huge move alone is NOT a reason to drop a trade, because
real squeezes are exactly what a short's record must show."""
from __future__ import annotations

import numpy as np
import pandas as pd

GAP, NEAR_DAYS, FIT = 1.8, 7, 1.5


def split_dates(actions: pd.DataFrame) -> dict[str, list[tuple[pd.Timestamp, float]]]:
    s = actions[(actions["type"] == "split") & (actions["value"] > 0)]
    out: dict = {}
    for t, d, v in zip(s["ticker"], pd.to_datetime(s["ex_date"]), s["value"]):
        out.setdefault(t, []).append((d, float(v)))
    return out


def why_bad(dates, opens, closes, volumes, splits: list[tuple[pd.Timestamp, float]]) -> str | None:
    """`dates` etc.: adjusted bars from the close before the trade to its last day. 'split' when an
    overnight gap of GAP or more matches the ratio of a split recorded within NEAR_DAYS (so the
    adjustment landed on the wrong day); 'no volume' when a gap that size sits on an untraded bar."""
    o, c, v = (np.asarray(x, dtype=float) for x in (opens, closes, volumes))
    gap = o[1:] / c[:-1]
    for i in np.flatnonzero((gap >= GAP) | (gap <= 1 / GAP)):
        day = pd.Timestamp(str(dates[i + 1]))
        for d, ratio in splits:
            if abs((d - day).days) <= NEAR_DAYS and (1 / FIT <= gap[i] * ratio <= FIT or 1 / FIT <= gap[i] / ratio <= FIT):
                return "split"
        if not v[i + 1] > 0 or not v[i] > 0:
            return "no volume"
    return None
