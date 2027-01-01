"""A wave as a life cycle: formation, ignition, expansion, maturity, decay; and what can go wrong: a failed breakout. For rises and, mirrored, for falls.

Rules fixed on 2026-12-31 before any result was seen. s is +1 for a rise, -1 for a fall. For each category a base of B sessions and a fast window of F sessions:
  micro   B 10, F 3, followed 5 sessions       short   B 20, F 5, followed 21
  medium  B 63, F 21, followed 63              long    B 126, F 42, followed 126 (up to 252 in the notes; a full year is not over for too many recent cases)
Everything is measured against the stock's own normal: `unit(n)` is its usual daily swing of the half year before, without the market's part, times the square root of n sessions.
  Level        the highest close of the B sessions before today (lowest for a fall)
  Formation    within one unit(F) of the level but not through it, no abnormal move of 1.5 units over B yet, and at least two of three:
                 compression      daily swings over F' = max(F, 5) at most 75% of those over the 60 sessions before
                 relative         ahead of the S&P 500 over F, and by more than over the F sessions before
                 pressure         less volume on falling days over B/2 than over the B/2 before (on rising days for a fall)
  Ignition     closed through the level within the last max(1, F/5) sessions and still beyond it, with 1.5 times the usual volume on the day it broke
  Expansion    an abnormal move of 2 units over B, still ahead over F, within one unit(F) of the best close of B
  Maturity     as expansion, but 2.5 units from its own B-average, or the last F sessions brought less than half the pace of the B before
  Decay        expansion or maturity within the last F sessions, and now beyond the wrong side of its B/2-average
  Failed       ignition within the last F sessions, and now back through the level by half a unit(1)
When several fit, the first of: failed, ignition, maturity, expansion, decay, formation. Stages can be skipped; nothing forces a stock through all of them."""
from __future__ import annotations

import numpy as np
import pandas as pd

CATEGORIES = {"micro": (10, 3, 5), "short": (20, 5, 21), "medium": (63, 21, 63), "long": (126, 42, 126)}       # base, fast, sessions followed
WORDS = {"micro": ("Micro", "1 to 5 days"), "short": ("Short-term", "5 to 20 days"), "medium": ("Medium-term", "21 to 63 days"), "long": ("Long-term", "63 to 252 days")}
STAGES = ("none", "formation", "ignition", "expansion", "maturity", "decay", "failed")
NONE, FORMATION, IGNITION, EXPANSION, MATURITY, DECAY, FAILED = range(7)
NAMES = ("no wave", "forming", "igniting", "expanding", "mature", "fading", "failed")
TIGHT, HEAVY, QUIET, BIG, FAR = 0.75, 1.5, 1.5, 2.0, 2.5


def recent(a: np.ndarray, n: int) -> np.ndarray:
    """True where `a` held today or on one of the n - 1 sessions before."""
    k = np.vstack([np.zeros((1, a.shape[1]), "i4"), np.cumsum(a, 0, dtype="i4")])
    i = np.arange(1, len(a) + 1)
    return (k[i] - k[np.maximum(i - n, 0)]) > 0


def base(close: pd.DataFrame, spy: pd.Series) -> dict:
    """What all categories share: returns, the running return beyond the market's part, and the usual swing known the day before."""
    r, m = close.pct_change(fill_method=None), spy.pct_change(fill_method=None)
    r = r.where(r.abs() < 1.5)
    mm = m.rolling(252, min_periods=126).mean()
    beta = (r.mul(m, axis=0).rolling(252, min_periods=126).mean() - r.rolling(252, min_periods=126).mean().mul(mm, axis=0)).div(m.rolling(252, min_periods=126).var(), axis=0).clip(-1, 4)
    own = r.sub(beta.shift(1).mul(m, axis=0))
    sd = own.rolling(126, min_periods=63).std()
    return {"r": r, "m": m, "own": own.fillna(0).cumsum(), "sd": sd.where(sd > 5e-4)}


def category(name: str, close: pd.DataFrame, volume: pd.DataFrame, b: dict) -> dict:
    """{side: {stage, level, size (abnormal move over B in units), room (distance to the level in units; positive: not through yet), points (0 to 3 signs of formation), compression, relative, pressure}}"""
    B, F, _ = CATEGORIES[name]
    c, r, sd, own = close, b["r"], b["sd"], b["own"]
    u = lambda n: sd.shift(1) * n ** 0.5
    ahead = own - own.shift(F)
    before, over = own.shift(F) - own.shift(2 * F), own - own.shift(B)
    size = (over / (sd.shift(B) * B ** 0.5)).clip(-20, 20)
    n5 = max(F, 5)
    calm = (r.rolling(n5).std() / r.shift(n5).rolling(60, min_periods=40).std() <= TIGHT).to_numpy()
    usual = volume.shift(1).rolling(50, min_periods=25).mean()
    mean, half, h = c.rolling(B).mean(), c.rolling(max(B // 2, 3)).mean(), max(B // 2, 3)
    vol_all = volume.rolling(h).sum()
    out = {}
    for s in (1, -1):
        prior = (c.shift(1).rolling(B).max() if s > 0 else c.shift(1).rolling(B).min())
        through = (s * (c - prior) > 0).to_numpy()
        broke = through & (volume >= HEAVY * usual).to_numpy()
        # the level that was broken stays the level while the breakout is young
        lv = prior.where(broke).ffill(limit=F).to_numpy()
        lit = recent(broke, max(1, F // 5)) & (s * (c.to_numpy() - lv) > 0)
        against = volume.where(s * r < 0, 0.0).rolling(h).sum() / vol_all
        eased = (against < against.shift(h)).to_numpy()
        gains = ((s * ahead > 0) & (s * ahead > s * before)).to_numpy()
        room = (s * (prior / c - 1) / u(F)).to_numpy()
        points = calm.astype("i1") + gains.astype("i1") + eased.astype("i1")
        forming = (room >= 0) & (room <= 1) & (s * size < QUIET).to_numpy() & (points >= 2)
        best = (c.rolling(B).max() if s > 0 else c.rolling(B).min())
        big = (s * size >= BIG).to_numpy() & (s * ahead > 0).to_numpy() & (s * (best / c - 1) / u(F) <= 1).to_numpy()
        far = (s * (c / mean - 1) / u(B)).to_numpy() >= FAR
        slow = (s * ahead / F < 0.5 * s * (over - ahead) / (B - F)).to_numpy()
        old = big & (far | slow)
        gone = recent(np.vstack([np.zeros((1, big.shape[1]), bool), big[:-1]]), F) & ~big & (s * (c - half) < 0).to_numpy()
        broke_before = recent(np.vstack([np.zeros((1, broke.shape[1]), bool), broke[:-1]]), F)
        fail = broke_before & (s * (c.to_numpy() / lv - 1) < -0.5 * sd.shift(1).to_numpy())
        stage = np.select([fail, lit, old, big, gone, forming], [FAILED, IGNITION, MATURITY, EXPANSION, DECAY, FORMATION], NONE).astype("i1")
        stage[~np.isfinite(sd.to_numpy()) | ~np.isfinite(c.to_numpy())] = NONE
        level = np.where(np.isin(stage, (IGNITION, FAILED)), lv, prior.to_numpy())
        out[s] = {"stage": stage, "level": level, "size": s * size.to_numpy(), "room": room, "points": points, "compression": calm, "relative": gains, "pressure": eased, "heavy": (volume / usual).to_numpy()}
    return out
