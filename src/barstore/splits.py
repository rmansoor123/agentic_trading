"""Put a stock's older bars in today's shares, using only the splits its price history really shows.

A few recorded splits do not match the prices (LILAK 2026-06-17: no break at all; MSGK 2026-10-27: the break came a day
earlier). Applying those would create the very error this removes, so each split is checked against the overnight move."""
from __future__ import annotations

import numpy as np
import pandas as pd

NEAR = 2                    # sessions either side of the recorded date
SURE = 1.10                 # a mismatch smaller than this cannot be told from an ordinary day


def break_at(g: pd.DataFrame, ex_date: str, value: float) -> int | None:
    """Row of `g` (one stock, by date) where the split shows: the recorded day first, then its neighbours. None if nowhere."""
    i = int(g["date"].astype(str).searchsorted(ex_date))
    o, c, size = g["open"].to_numpy(float), g["close"].to_numpy(float), abs(np.log(value))
    for j in [i] + [i + s * k for k in range(1, NEAR + 1) for s in (-1, 1)]:
        if 0 < j < len(g) and o[j] > 0 and c[j - 1] > 0 and abs(np.log(o[j] / c[j - 1] * value)) < size / 2:
            return j
    return None


def adjust(g: pd.DataFrame, splits: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """(bars with prices and volume in the latest shares, recorded split dates that the prices do not show)."""
    g = g.reset_index(drop=True)
    if g.empty or splits.empty:
        return g, []
    first, last = str(g["date"].iloc[0]), str(g["date"].iloc[-1])
    factor, unseen = np.ones(len(g)), []
    for ex, value in zip(splits["ex_date"].astype(str), splits["value"].astype(float)):
        if not first < ex <= last or value <= 0 or value == 1:
            continue
        j = break_at(g, ex, value)
        if j is not None:
            factor[:j] /= value
        elif max(value, 1 / value) >= SURE:
            unseen.append(ex)
    if (factor == 1).all():
        return g, unseen
    g = g.copy()
    for k in ("open", "high", "low", "close"):
        g[k] = g[k] * factor
    g["volume"] = g["volume"] / factor
    return g, unseen
