"""One place for what trading costs, used by the studies, the forward journal and the accounts alike. Everything here is an assumption, not a measurement: we have no broker's fills and no lender's data.
  one way      half the spread and slippage by dollars traded a day (lab/engine.py LIQUID), plus the price the order itself moves: IMPACT x daily swing x square root of its share of the day's dollars
  borrowing    a year, for shorts: the usual case by kind of stock, and the hard case by how sure we are that the shares can be had at all"""
from __future__ import annotations

import numpy as np

from barstore.lab import engine as E

IMPACT, STAKE, YEAR = 0.1, 10_000.0, 252                          # STAKE: the order a study assumes; an account uses its own orders
USUAL, SMALL, THIN = 0.01, 0.03, 20e6
TIERS = ((0.30, 0.15), (0.15, 0.05))                              # from this share of the company sold short: a year
EASY, UNKNOWN, HARD = range(3)
WORDS = ("easy", "unknown", "hard")
HARD_CASE = np.array([0.01, 0.10, 0.50])
LIQUID, CROWDED, LIGHT = 200e6, 0.30, 0.10


def one_way(dollars, swing=None, order=STAKE) -> np.ndarray:
    """Cost of one way as a share of the order. dollars: usual dollars a day; swing: usual daily swing (unknown: 3%)."""
    d = np.nan_to_num(np.asarray(dollars, float))
    s = np.full(d.shape, .03) if swing is None else np.nan_to_num(np.asarray(swing, float), nan=.03)
    return E.costs(d) + IMPACT * s * np.sqrt(np.abs(order) / np.maximum(d, 1e5))


def borrow_rate(short, dollars) -> np.ndarray:
    """The usual case. short: share of the company sold short (unknown counts as none)."""
    r, short = np.where(np.nan_to_num(dollars) < THIN, SMALL, USUAL), np.nan_to_num(short)
    for least, rate in reversed(TIERS):
        r = np.where(short >= least, np.maximum(r, rate), r)
    return r


def availability(short, dollars) -> np.ndarray:
    """How sure it is that the shares can be borrowed: EASY, UNKNOWN or HARD. An unknown short interest is never easy."""
    short, d = np.asarray(short, float), np.nan_to_num(np.asarray(dollars, float))
    with np.errstate(invalid="ignore"):
        return np.where(short >= CROWDED, HARD, np.where((d >= LIQUID) & (short < LIGHT), EASY, UNKNOWN))


def borrow_hard(short, dollars) -> np.ndarray:
    return np.maximum(HARD_CASE[availability(short, dollars)], borrow_rate(short, dollars))


def describe() -> dict:
    """For the fingerprint of an evening."""
    return {"liquid": E.LIQUID, "impact": IMPACT, "stake": STAKE, "borrow": [USUAL, SMALL, THIN, TIERS], "hard": HARD_CASE.tolist(), "gone": E.GONE}
