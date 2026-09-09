"""Metrics a professional desk expects that the library was missing — pure functions.

Audited 2026-09-08 against what the platform already computed. The 51 existing metrics
covered trend, oscillators, valuation and short-horizon returns well, and had almost
nothing on RISK, TREND QUALITY, MONEY FLOW or LIQUIDITY — and left three stored data
sources entirely unused: 382k dividends, 9.5k splits, and shares outstanding.

Each function below fills a specific gap and says which:

RISK — the largest hole. The platform sized trades in ATR and never measured beta,
realised volatility, or drawdown. ATR is not volatility: it includes gaps and is a
mean of ranges, while realised vol is the standard deviation of close-to-close returns,
which is what every risk model and option price actually uses.

TREND QUALITY — `ma_cross` says a trend exists; regression R-squared says whether it is
orderly or a stagger. Two names with identical 50/200 spreads can have completely
different tradeability.

MONEY FLOW — `obv_slope` is a crude running total. MFI and Chaikin weight by where
price closed within its range, which is what separates accumulation from a drift up on
no conviction.

LIQUIDITY — Amihud illiquidity and turnover are established cross-sectional factors and
were absent entirely.

All return None on insufficient data; none raises.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

_TRADING_DAYS = 252


def _clean(s) -> pd.Series:
    return pd.Series(s, dtype="float64").dropna()


# ---- risk ---------------------------------------------------------------

def beta(closes: pd.Series, bench_closes: pd.Series, window: int = 252) -> float | None:
    """Sensitivity to the benchmark: cov(r, rb) / var(rb).

    The single most-used risk number on a desk and previously absent. A 2-ATR stop on a
    0.5-beta name and on a 2.0-beta name are different risks even at identical ATR,
    because one moves with the market and one does not.
    """
    r = _clean(closes).pct_change().dropna()
    rb = _clean(bench_closes).pct_change().dropna()
    n = min(len(r), len(rb), window)
    if n < 60:
        return None
    r, rb = r.iloc[-n:].to_numpy(), rb.iloc[-n:].to_numpy()
    var = rb.var()
    return float(np.cov(r, rb)[0, 1] / var) if var > 0 else None


def realized_vol(closes: pd.Series, window: int = 20) -> float | None:
    """Annualised standard deviation of close-to-close returns.

    NOT the same as ATR. ATR averages daily RANGES and includes gaps; realised vol is
    the dispersion of returns, which is what risk models and option prices use. A name
    with a wide daily range that closes near its open has high ATR and low realised vol.
    """
    r = _clean(closes).pct_change().dropna()
    if len(r) < window:
        return None
    return float(r.tail(window).std(ddof=1) * np.sqrt(_TRADING_DAYS))


def vol_percentile(closes: pd.Series, window: int = 20,
                   lookback: int = 252) -> float | None:
    """Where current volatility sits in its OWN history, 0 to 1.

    Absolute volatility says little — 30% is calm for a biotech and extreme for a
    utility. The percentile is what tells you a name is unusually quiet, which is the
    condition that precedes expansion.
    """
    r = _clean(closes).pct_change().dropna()
    if len(r) < window + lookback // 4:
        return None
    rv = r.rolling(window).std(ddof=1).dropna()
    if len(rv) < 30:
        return None
    hist = rv.tail(lookback)
    return float((hist < rv.iloc[-1]).mean())


def downside_vol(closes: pd.Series, window: int = 60) -> float | None:
    """Annualised deviation of NEGATIVE returns only.

    Investors do not dislike upside dispersion. Splitting it is what separates a name
    that is volatile because it rises in bursts from one that is volatile because it
    collapses.
    """
    r = _clean(closes).pct_change().dropna()
    if len(r) < window:
        return None
    neg = r.tail(window)
    neg = neg[neg < 0]
    if len(neg) < 5:
        return 0.0
    return float(neg.std(ddof=1) * np.sqrt(_TRADING_DAYS))


def max_drawdown(closes: pd.Series, window: int = 252) -> float | None:
    """Deepest peak-to-trough fall over the window, as a negative fraction.

    How much pain this name has actually inflicted, which position sizing should respect
    and ATR alone cannot tell you.
    """
    c = _clean(closes).tail(window)
    if len(c) < 30:
        return None
    peak = c.cummax()
    return float((c / peak - 1.0).min())


def drawdown_from_high(closes: pd.Series, window: int = 252) -> float | None:
    """Current distance below the running high — where the name sits in its own cycle."""
    c = _clean(closes).tail(window)
    if len(c) < 30:
        return None
    hi = float(c.max())
    return float(c.iloc[-1] / hi - 1.0) if hi > 0 else None


# ---- trend quality ------------------------------------------------------

def trend_slope_r2(closes: pd.Series, window: int = 63) -> dict | None:
    """Least-squares fit of LOG price against time: annualised slope and R-squared.

    `ma_cross` says a trend exists. R-squared says whether it is orderly or a stagger —
    two names with identical 50/200 spreads can be completely different trades, and only
    this distinguishes them. Log price so the slope is a compounding rate, comparable
    across price levels.
    """
    c = _clean(closes).tail(window)
    if len(c) < window or (c <= 0).any():
        return None
    y = np.log(c.to_numpy())
    x = np.arange(len(y), dtype="float64")
    slope, intercept = np.polyfit(x, y, 1)
    pred = slope * x + intercept
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return {"slope": float(slope * _TRADING_DAYS), "r2": float(r2)}


def ma_slope(closes: pd.Series, ma_window: int = 200,
             lookback: int = 21) -> float | None:
    """Rate of change of a moving average — is the long trend rising or rolling over?

    The trend template checks that the 200-DMA is rising; this exposes BY HOW MUCH, so
    a flattening trend can be distinguished from an accelerating one.
    """
    c = _clean(closes)
    if len(c) < ma_window + lookback:
        return None
    ma = c.rolling(ma_window).mean().dropna()
    if len(ma) < lookback + 1:
        return None
    prior = float(ma.iloc[-lookback - 1])
    return float(ma.iloc[-1] / prior - 1.0) if prior > 0 else None


def directional_index(high: pd.Series, low: pd.Series, close: pd.Series,
                      period: int = 14) -> dict | None:
    """+DI and -DI, the DIRECTIONAL components ADX discards.

    ADX gives strength with no direction, so a strong downtrend and a strong uptrend
    look identical. The platform gated on ADX alone and could not tell them apart.
    """
    h, l, c = _clean(high), _clean(low), _clean(close)
    n = min(len(h), len(l), len(c))
    if n < period * 2:
        return None
    h, l, c = h.iloc[-n:], l.iloc[-n:], c.iloc[-n:]
    up = h.diff()
    down = -l.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    denom = atr.replace(0, np.nan)
    pdi = 100 * pd.Series(plus_dm, index=h.index).rolling(period).mean() / denom
    mdi = 100 * pd.Series(minus_dm, index=h.index).rolling(period).mean() / denom
    if pd.isna(pdi.iloc[-1]) or pd.isna(mdi.iloc[-1]):
        return None
    return {"plus_di": float(pdi.iloc[-1]), "minus_di": float(mdi.iloc[-1]),
            "di_spread": float(pdi.iloc[-1] - mdi.iloc[-1])}


# ---- volatility structure -----------------------------------------------

def bollinger_width(closes: pd.Series, period: int = 20, k: float = 2.0) -> float | None:
    """Band width as a fraction of the middle band — the SQUEEZE measure.

    The platform stored %B (position inside the bands) but not width. %B cannot tell a
    coiled spring from a wide, drifting range, and the squeeze is the setup.
    """
    c = _clean(closes)
    if len(c) < period:
        return None
    w = c.tail(period)
    mid = float(w.mean())
    sd = float(w.std(ddof=0))
    return float(2 * k * sd / mid) if mid > 0 else None


def squeeze_percentile(closes: pd.Series, period: int = 20,
                       lookback: int = 126) -> float | None:
    """Where band width sits in its own history — 0 means the tightest it has been.

    A width of 8% means nothing in isolation. Near zero here is the classic
    volatility-contraction precursor.
    """
    c = _clean(closes)
    if len(c) < period + lookback // 2:
        return None
    mid = c.rolling(period).mean()
    sd = c.rolling(period).std(ddof=0)
    width = (4 * sd / mid).dropna()
    if len(width) < 30:
        return None
    hist = width.tail(lookback)
    return float((hist < width.iloc[-1]).mean())


# ---- money flow ---------------------------------------------------------

def money_flow_index(high: pd.Series, low: pd.Series, close: pd.Series,
                     volume: pd.Series, period: int = 14) -> float | None:
    """Volume-weighted RSI, 0-100.

    RSI counts up and down days equally whether they came on heavy or light volume. MFI
    weights each by dollar flow, which is what distinguishes real accumulation from
    drift.
    """
    h, l, c, v = _clean(high), _clean(low), _clean(close), _clean(volume)
    n = min(len(h), len(l), len(c), len(v))
    if n < period + 1:
        return None
    h, l, c, v = h.iloc[-n:], l.iloc[-n:], c.iloc[-n:], v.iloc[-n:]
    tp = (h + l + c) / 3
    flow = tp * v
    delta = tp.diff()
    pos = flow.where(delta > 0, 0.0).rolling(period).sum()
    neg = flow.where(delta < 0, 0.0).rolling(period).sum()
    if pd.isna(pos.iloc[-1]) or pd.isna(neg.iloc[-1]):
        return None
    if neg.iloc[-1] == 0:
        return 100.0
    ratio = pos.iloc[-1] / neg.iloc[-1]
    return float(100 - 100 / (1 + ratio))


def chaikin_money_flow(high: pd.Series, low: pd.Series, close: pd.Series,
                       volume: pd.Series, period: int = 20) -> float | None:
    """Volume weighted by WHERE in its range each bar closed, summed over the period.

    Positive means bars are closing in their upper halves on volume — accumulation.
    OBV only knows whether the close was up or down; this knows how convincingly.
    """
    h, l, c, v = _clean(high), _clean(low), _clean(close), _clean(volume)
    n = min(len(h), len(l), len(c), len(v))
    if n < period:
        return None
    h, l, c, v = h.iloc[-n:], l.iloc[-n:], c.iloc[-n:], v.iloc[-n:]
    rng = (h - l).replace(0, np.nan)
    mfm = ((c - l) - (h - c)) / rng
    mfv = (mfm * v).tail(period)
    vol = v.tail(period).sum()
    return float(mfv.sum() / vol) if vol > 0 else None


def up_down_volume_ratio(closes: pd.Series, volume: pd.Series,
                         window: int = 50) -> float | None:
    """Volume on up days divided by volume on down days.

    Above 1 means the name trades more heavily when it rises. A long-standing
    accumulation measure and absent from the library.
    """
    c, v = _clean(closes), _clean(volume)
    n = min(len(c), len(v))
    if n < window + 1:
        return None
    c, v = c.iloc[-n:], v.iloc[-n:]
    delta = c.diff()
    up = v.where(delta > 0, 0.0).tail(window).sum()
    down = v.where(delta < 0, 0.0).tail(window).sum()
    return float(up / down) if down > 0 else None


# ---- liquidity ----------------------------------------------------------

def amihud_illiquidity(closes: pd.Series, volume: pd.Series,
                       window: int = 21) -> float | None:
    """Mean |return| per dollar of volume, scaled — price impact per unit traded.

    An established cross-sectional factor (Amihud 2002) and absent entirely. Higher
    means the price moves more for the same money, i.e. thinner than dollar volume
    alone suggests.
    """
    c, v = _clean(closes), _clean(volume)
    n = min(len(c), len(v))
    if n < window + 1:
        return None
    c, v = c.iloc[-n:], v.iloc[-n:]
    r = c.pct_change().abs()
    dollar = (c * v).replace(0, np.nan)
    ratio = (r / dollar).dropna().tail(window)
    return float(ratio.mean() * 1e9) if len(ratio) else None


def turnover(volume: pd.Series, shares_outstanding: float | None,
             window: int = 21) -> float | None:
    """Average daily volume as a fraction of shares outstanding.

    Dollar volume says whether YOU can trade it; turnover says how much of the company
    changes hands, which is the liquidity measure that is comparable across price levels.
    """
    if not shares_outstanding or shares_outstanding <= 0:
        return None
    v = _clean(volume)
    if len(v) < window:
        return None
    return float(v.tail(window).mean() / shares_outstanding)


# ---- structure ----------------------------------------------------------

def distance_from_52w(closes: pd.Series, window: int = 252) -> dict | None:
    """Distance to the 52-week high and low as fractions.

    `pct_52w` gives position WITHIN the range but not how far either edge is. A name at
    0.5 could be 5% from both edges or 40% from both.
    """
    c = _clean(closes).tail(window)
    if len(c) < 60:
        return None
    hi, lo, last = float(c.max()), float(c.min()), float(c.iloc[-1])
    return {"to_high": (last / hi - 1.0) if hi > 0 else None,
            "to_low": (last / lo - 1.0) if lo > 0 else None}


def higher_high_count(high: pd.Series, low: pd.Series, window: int = 20,
                      swing: int = 3) -> int | None:
    """Net count of higher swing highs minus lower swing lows.

    A structural read on trend that no moving average captures: price can sit above its
    200-DMA while making lower highs.
    """
    h, l = _clean(high).tail(window), _clean(low).tail(window)
    if len(h) < swing * 2 + 1:
        return None
    hh = ll = 0
    hv, lv = h.to_numpy(), l.to_numpy()
    for i in range(swing, len(hv) - swing):
        if hv[i] == max(hv[i - swing:i + swing + 1]):
            hh += 1
        if lv[i] == min(lv[i - swing:i + swing + 1]):
            ll += 1
    return int(hh - ll)


def shares_change(current: float | None, prior: float | None) -> float | None:
    """Fractional change in shares outstanding — buybacks shrink it, dilution grows it.

    Negative is a buyback. Stored in `securities` and never used.
    """
    if not current or not prior or prior <= 0:
        return None
    return float(current / prior - 1.0)
