"""Technical indicator math — pure functions on price Series.

Every function returns a float (or a small dict of floats), or None when the
input is too short to compute the indicator. No IO, no config; thresholds and
flag classification live in `flags.py`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _clean(s: pd.Series) -> pd.Series:
    return pd.Series(s, dtype="float64").dropna().reset_index(drop=True)


def rsi(closes: pd.Series, period: int = 14) -> float | None:
    c = _clean(closes)
    if len(c) < period + 1:
        return None
    delta = c.diff().dropna()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.rolling(period).mean().iloc[-1]
    avg_loss = loss.rolling(period).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100.0 - 100.0 / (1.0 + rs))


def macd(closes: pd.Series, fast: int = 12, slow: int = 26,
         signal: int = 9) -> dict | None:
    c = _clean(closes)
    if len(c) < slow + signal:
        return None
    ema_fast = c.ewm(span=fast, adjust=False).mean()
    ema_slow = c.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return {"macd": float(macd_line.iloc[-1]),
            "signal": float(signal_line.iloc[-1]),
            "hist": float(hist.iloc[-1])}


def bollinger_pctb(closes: pd.Series, period: int = 20, k: float = 2.0) -> float | None:
    c = _clean(closes)
    if len(c) < period:
        return None
    window = c.tail(period)
    sma = window.mean()
    std = window.std(ddof=0)
    upper = sma + k * std
    lower = sma - k * std
    if upper == lower:
        return None
    return float((c.iloc[-1] - lower) / (upper - lower))


def ma_cross(closes: pd.Series) -> dict | None:
    c = _clean(closes)
    if len(c) < 200:
        return None
    ma50 = c.tail(50).mean()
    ma200 = c.tail(200).mean()
    if ma200 == 0:
        return None
    return {"ma50": float(ma50), "ma200": float(ma200),
            "spread_pct": float((ma50 - ma200) / ma200)}


def _true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat([(high - low).abs(),
                    (high - prev_close).abs(),
                    (low - prev_close).abs()], axis=1).max(axis=1)
    return tr


def atr_pct(high: pd.Series, low: pd.Series, close: pd.Series,
            period: int = 14) -> float | None:
    h, l, c = _clean(high), _clean(low), _clean(close)
    if min(len(h), len(l), len(c)) < period + 1:
        return None
    tr = _true_range(h, l, c)
    atr = tr.rolling(period).mean().iloc[-1]
    last = c.iloc[-1]
    if last == 0:
        return None
    return float(atr / last)


def adx(high: pd.Series, low: pd.Series, close: pd.Series,
        period: int = 14) -> float | None:
    h, l, c = _clean(high), _clean(low), _clean(close)
    n = min(len(h), len(l), len(c))
    if n < 2 * period + 1:
        return None
    h, l, c = h.tail(n), l.tail(n), c.tail(n)
    up_move = h.diff()
    down_move = -l.diff()
    plus_dm = ((up_move > down_move) & (up_move > 0)) * up_move
    minus_dm = ((down_move > up_move) & (down_move > 0)) * down_move
    tr = _true_range(h, l, c)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr
    # np.nan, NOT pd.NA: pd.NA promotes the Series to object dtype, and the .ewm()
    # on the next line then raises "No numeric types to aggregate". metrics.compute
    # catches failures and yields None, so ADX did not compute a weak value — it
    # CRASHED, silently, for 20.6% of the universe. Every consumer then read the null
    # as if the gate had passed.
    denom = (plus_di + minus_di).replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / denom
    adx_series = dx.ewm(alpha=1 / period, adjust=False).mean()
    val = adx_series.iloc[-1]
    if pd.isna(val):
        return None
    return float(val)


def stochastic(high: pd.Series, low: pd.Series, close: pd.Series,
               k: int = 14, d: int = 3) -> dict | None:
    h, l, c = _clean(high), _clean(low), _clean(close)
    n = min(len(h), len(l), len(c))
    if n < k:
        return None
    h, l, c = h.tail(n), l.tail(n), c.tail(n)
    lowest = l.rolling(k).min()
    highest = h.rolling(k).max()
    rng = (highest - lowest).replace(0, np.nan)   # object dtype breaks .rolling() below
    k_series = 100 * (c - lowest) / rng
    d_series = k_series.rolling(d).mean()
    k_val = k_series.iloc[-1]
    d_val = d_series.iloc[-1]
    if pd.isna(k_val):
        return None
    return {"k": float(k_val),
            "d": float(d_val) if not pd.isna(d_val) else float(k_val)}


def obv_slope(closes: pd.Series, volumes: pd.Series, window: int = 20) -> float | None:
    c = _clean(closes)
    v = pd.Series(volumes, dtype="float64").reset_index(drop=True)
    n = min(len(c), len(v))
    if n < window + 1:
        return None
    c, v = c.tail(n).reset_index(drop=True), v.tail(n).reset_index(drop=True)
    direction = c.diff().fillna(0.0)
    signed = v * direction.apply(lambda x: 1.0 if x > 0 else (-1.0 if x < 0 else 0.0))
    obv = signed.cumsum()
    tail = obv.tail(window).reset_index(drop=True)
    # slope of a simple linear fit over the window (sign is what matters)
    idx = pd.Series(range(len(tail)), dtype="float64")
    cov = ((idx - idx.mean()) * (tail - tail.mean())).sum()
    var = ((idx - idx.mean()) ** 2).sum()
    if var == 0:
        return None
    return float(cov / var)


def pct_52w(closes: pd.Series, window: int = 252) -> float | None:
    c = _clean(closes)
    if len(c) < 2:
        return None
    w = c.tail(window)
    lo, hi = w.min(), w.max()
    if hi == lo:
        return None
    return float((c.iloc[-1] - lo) / (hi - lo))


def momentum(closes: pd.Series, window: int = 63) -> float | None:
    c = _clean(closes)
    if len(c) < window + 1:
        return None
    past = c.iloc[-(window + 1)]
    if past == 0:
        return None
    return float(c.iloc[-1] / past - 1.0)
