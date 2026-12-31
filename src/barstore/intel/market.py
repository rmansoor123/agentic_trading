"""The state of the market, its sectors and its industries. Rules fixed on 2026-12-31 before any result was seen; what followed each state is measured in results.json.

Market, from trend, breadth and swings:
  bullish       S&P 500 at least 2% above its 200-day average and up over 63 sessions, with half of all stocks or more above their own 200-day average
  bearish       at least 2% below it and down over 63 sessions, with fewer than half above theirs
  sideways      within 4% of the average, within 4% over 63 sessions, daily swings at most 1%
  transitional  everything else: the signs disagree
Groups (sector or industry, at least 5 stocks), by the average member against the average stock:
  strengthening ahead over 63 and over 21 sessions, and more members above their 50-day average than 21 sessions ago
  emerging      behind over 63, ahead over 21, and more members above it than before
  weakening     behind over both, and fewer above it
  fading        ahead over 63, behind over 21, and fewer above it
  steady        the rest"""
from __future__ import annotations

import numpy as np
import pandas as pd

STATES = ("bullish", "bearish", "sideways", "transitional")
GROUPS = ("strengthening", "emerging", "fading", "weakening", "steady")
LEAST = 5


def regime(x: pd.DataFrame) -> np.ndarray:
    """x: m_spy_200, m_spy_63, m_above200, m_vol of each day."""
    up = (x["m_spy_200"] >= .02) & (x["m_spy_63"] > 0) & (x["m_above200"] >= .5)
    down = (x["m_spy_200"] <= -.02) & (x["m_spy_63"] < 0) & (x["m_above200"] < .5)
    flat = (x["m_spy_200"].abs() <= .04) & (x["m_spy_63"].abs() <= .04) & (x["m_vol"] <= .01)
    return np.select([up, down, flat], STATES[:3], STATES[3])


def groups(close: pd.DataFrame, ok: pd.DataFrame, label: np.ndarray) -> dict[str, pd.DataFrame]:
    """Per day and group: n, ahead_21, ahead_63 (against the average stock), above (share above the 50-day average), was (the same 21 sessions ago), state."""
    names = sorted({x for x in label if x})
    known = ok & close.notna()
    out = {}
    member = pd.Series(label, close.columns)
    n = known.T.groupby(member).sum().T.reindex(columns=names)
    enough = n >= LEAST
    for h in (21, 63):
        r = close.pct_change(h, fill_method=None).where(known).clip(-.95, 3)
        out[f"ahead_{h}"] = r.T.groupby(member).mean().T.reindex(columns=names).sub(r.mean(axis=1), axis=0).where(enough)
    a = (close > close.rolling(50, min_periods=40).mean()).where(known).astype("float32")
    out["above"] = a.T.groupby(member).mean().T.reindex(columns=names).where(enough)
    out["was"], out["n"] = out["above"].shift(21), n
    s, l, rise = out["ahead_21"] > 0, out["ahead_63"] > 0, out["above"] > out["was"]
    fall = out["above"] < out["was"]
    st = np.select([(l & s & rise).to_numpy(), (~l & s & rise).to_numpy(), (l & ~s & fall).to_numpy(), (~l & ~s & fall).to_numpy()], GROUPS[:4], GROUPS[4]).astype(object)
    st[~(enough & out["was"].notna()).to_numpy()] = None
    out["state"] = pd.DataFrame(st, close.index, names)
    return out
