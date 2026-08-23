"""Relative-strength helpers — pure functions."""
from __future__ import annotations

import pandas as pd

from .technical import momentum


def rel_strength(ticker_return: float, ref_return: float) -> float:
    """Excess return of the ticker over a reference (benchmark or sector)."""
    return float(ticker_return - ref_return)


def window_return(closes: pd.Series, window: int = 63) -> float | None:
    """Simple return over the trailing `window` bars; None if insufficient."""
    return momentum(closes, window=window)
