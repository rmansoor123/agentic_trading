"""Signed volume: who was paying up.

Every trade has a buyer and a seller; what can be measured is which side was the
aggressor. Two standard estimators, one for each kind of data we hold:

Tick rule (live trades, no quotes needed)
    A trade above the previous different price is buyer-initiated (+), below it
    seller-initiated (-); a trade at the same price keeps the last sign. On the EODHD
    stream (one venue, Cboe EDGX) this is the aggressor estimate available in real time.

Bulk volume classification (1-minute bars; Easley, Lopez de Prado & O'Hara 2012)
    A bar's buy fraction is Phi(dP / sigma), dP the bar's close-to-close change and sigma
    the standard deviation of 1-minute changes on the PREVIOUS session (no look-ahead);
    signed volume = V * (2 Phi - 1).

Net buying = signed volume / total volume, in [-1, 1].
"""
from __future__ import annotations

import math

import numpy as np


class TickRule:
    """Stateful tick-rule classifier for one ticker's trade stream."""

    def __init__(self):
        self.last_price: float | None = None
        self.last_sign = 0

    def sign(self, price: float) -> int:
        if self.last_price is not None:
            if price > self.last_price:
                self.last_sign = 1
            elif price < self.last_price:
                self.last_sign = -1
        self.last_price = price
        return self.last_sign


class NetBuying:
    """Running signed volume for one ticker's regular session, with a per-minute
    cumulative series (minute index since 09:30 -> cumulative signed volume) for the
    Live page's sparkline."""

    def __init__(self):
        self.rule = TickRule()
        self.buy = 0.0
        self.sell = 0.0
        self.series: dict[int, float] = {}

    def update(self, price: float, volume: float, minute: int) -> None:
        s = self.rule.sign(price)
        if s > 0:
            self.buy += volume
        elif s < 0:
            self.sell += volume
        self.series[int(minute)] = self.buy - self.sell

    @property
    def net(self) -> float:
        return self.buy - self.sell

    @property
    def ratio(self) -> float | None:
        tot = self.buy + self.sell
        return self.net / tot if tot > 0 else None

    def points(self, max_points: int = 78) -> list[list[float]]:
        """[[minute, cumulative net], ...] thinned to at most `max_points`."""
        if not self.series:
            return []
        keys = sorted(self.series)
        step = max(1, math.ceil(len(keys) / max_points))
        picked = keys[::step]
        if picked[-1] != keys[-1]:
            picked.append(keys[-1])
        return [[k, self.series[k]] for k in picked]


def _phi(x: np.ndarray) -> np.ndarray:
    """Standard normal CDF via the Abramowitz-Stegun 7.1.26 erf approximation
    (|error| < 1.5e-7) — vectorised, no scipy dependency."""
    x = np.asarray(x, float) / math.sqrt(2.0)
    s = np.sign(x)
    a = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * a)
    poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741
                + t * (-1.453152027 + t * 1.061405429))))
    erf = 1.0 - poly * np.exp(-a * a)
    return 0.5 * (1.0 + s * erf)


def bvc_signed(C: np.ndarray, V: np.ndarray, first_close: np.ndarray | None = None,
               sigma: np.ndarray | None = None) -> np.ndarray:
    """Signed volume per bar for day x minute arrays. dP at bar 0 is close - open-proxy
    (`first_close`, e.g. the bar's open; defaults to the bar's own close -> 0). `sigma`
    per day: the previous session's std of 1-minute changes (`prev_sigma`)."""
    C = np.asarray(C, float)
    V = np.asarray(V, float)
    base = C[:, :1] if first_close is None else np.asarray(first_close, float).reshape(-1, 1)
    dP = np.diff(np.hstack([base, C]), axis=1)
    sig = np.asarray(sigma, float).reshape(-1, 1) if sigma is not None else \
        np.nanstd(dP, axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = np.where(sig > 0, dP / sig, 0.0)
    return V * (2.0 * _phi(z) - 1.0)


def prev_sigma(C: np.ndarray) -> np.ndarray:
    """Per day: the std of 1-minute close changes on the PREVIOUS day (NaN on day 0)."""
    d = np.diff(np.asarray(C, float), axis=1)
    s = np.nanstd(d, axis=1)
    return np.concatenate([[np.nan], s[:-1]])


def net_ratio(signed: np.ndarray, V: np.ndarray, upto: int) -> np.ndarray:
    """Per day: sum(signed) / sum(V) over bars [0, upto)."""
    sv = np.nansum(signed[:, :upto], axis=1)
    tv = np.nansum(np.asarray(V, float)[:, :upto], axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(tv > 0, sv / tv, np.nan)
