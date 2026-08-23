"""Indicator catalog + assembly.

`analyze(ctx, thresholds)` runs every catalog indicator against a stock's
history and fundamentals, classifies each value as bullish / bearish / neutral
using config thresholds, and returns the per-indicator rows plus a tally.

Design: each catalog entry is `(name, category, value_fn, classify_fn)`.
`value_fn(ctx)` returns a float or None (None → neutral, "n/a"). `classify_fn`
maps a non-None value + the indicator's threshold sub-dict to a flag. ATR% is a
context indicator (volatility regime) and is always flagged neutral.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import technical as ti
from .relative import rel_strength, window_return

_RS_WINDOW = 63


@dataclass
class IndicatorContext:
    history: pd.DataFrame          # columns: open, high, low, close, volume
    fundamentals: dict             # securities row (pe, peg, ... ; 0/None = absent)
    bench_return: float | None     # benchmark (SPY) trailing 63d return
    sector_return: float | None    # sector-peer average trailing 63d return


# ---- small helpers -------------------------------------------------------

def _pos(fund: dict, key: str) -> float | None:
    """A ratio field is meaningful only when strictly positive; 0/None = absent."""
    v = fund.get(key)
    if v is None:
        return None
    v = float(v)
    return v if v > 0 else None


def _nz(fund: dict, key: str) -> float | None:
    """A signed quality field (margin, ROE); treat exactly 0 as absent."""
    v = fund.get(key)
    if v is None:
        return None
    v = float(v)
    return v if v != 0.0 else None


def _band(value: float, low: float, high: float,
          *, below_is_bull: bool) -> str:
    """Classify against a low/high band. below_is_bull flips the direction."""
    if below_is_bull:
        if value < low:
            return "bullish"
        if value > high:
            return "bearish"
    else:
        if value > high:
            return "bullish"
        if value < low:
            return "bearish"
    return "neutral"


# ---- value functions -----------------------------------------------------

def _closes(ctx: IndicatorContext) -> pd.Series:
    return pd.Series(ctx.history["close"], dtype="float64")


def _v_rsi(ctx):
    return ti.rsi(_closes(ctx))


def _v_macd(ctx):
    m = ti.macd(_closes(ctx))
    return None if m is None else m["hist"]


def _v_ma_cross(ctx):
    m = ti.ma_cross(_closes(ctx))
    return None if m is None else m["spread_pct"]


def _v_adx(ctx):
    return ti.adx(ctx.history["high"], ctx.history["low"], ctx.history["close"])


def _v_momentum(ctx):
    return ti.momentum(_closes(ctx))


def _v_bollinger(ctx):
    return ti.bollinger_pctb(_closes(ctx))


def _v_stochastic(ctx):
    s = ti.stochastic(ctx.history["high"], ctx.history["low"], ctx.history["close"])
    return None if s is None else s["k"]


def _v_pct_52w(ctx):
    return ti.pct_52w(_closes(ctx))


def _v_obv(ctx):
    return ti.obv_slope(_closes(ctx), pd.Series(ctx.history["volume"], dtype="float64"))


def _v_atr(ctx):
    return ti.atr_pct(ctx.history["high"], ctx.history["low"], ctx.history["close"])


def _v_eps_growth(ctx):
    eps = ctx.fundamentals.get("eps")
    est = ctx.fundamentals.get("eps_est_next_year")
    if not eps or est is None:
        return None
    eps = float(eps)
    if eps == 0:
        return None
    return (float(est) - eps) / abs(eps)


def _v_rs_spy(ctx):
    wr = window_return(_closes(ctx), _RS_WINDOW)
    if wr is None or ctx.bench_return is None:
        return None
    return rel_strength(wr, ctx.bench_return)


def _v_rs_sector(ctx):
    wr = window_return(_closes(ctx), _RS_WINDOW)
    if wr is None or ctx.sector_return is None:
        return None
    return rel_strength(wr, ctx.sector_return)


def _v_analyst(ctx):
    target = _pos(ctx.fundamentals, "analyst_target")
    if target is None:
        return None
    price = float(_closes(ctx).iloc[-1])
    if price <= 0:
        return None
    return (target - price) / price


def _adx_direction(ctx) -> str:
    """Price above its 50-day MA → up-trend, else down-trend."""
    m = ti.ma_cross(_closes(ctx))
    price = float(_closes(ctx).iloc[-1])
    if m is None:
        return "up" if price >= 0 else "down"
    return "up" if price >= m["ma50"] else "down"


# ---- classify functions --------------------------------------------------

def _c_rsi(v, t, ctx):
    return _band(v, t["oversold"], t["overbought"], below_is_bull=True)


def _c_sign(v, t, ctx):
    return "bullish" if v > 0 else ("bearish" if v < 0 else "neutral")


def _c_ma_cross(v, t, ctx):
    band = t["band"]
    return "bullish" if v > band else ("bearish" if v < -band else "neutral")


def _c_adx(v, t, ctx):
    if v < t["flat"]:
        return "neutral"
    if v > t["trend"]:
        return "bullish" if _adx_direction(ctx) == "up" else "bearish"
    return "neutral"


def _c_momentum(v, t, ctx):
    return "bullish" if v > t["up"] else ("bearish" if v < t["down"] else "neutral")


def _c_bollinger(v, t, ctx):
    # %B < 0 → below the lower band (oversold, bull); > 1 → above upper (bear)
    return "bullish" if v < 0 else ("bearish" if v > 1 else "neutral")


def _c_stochastic(v, t, ctx):
    return _band(v, t["low"], t["high"], below_is_bull=True)


def _c_pct_52w(v, t, ctx):
    return _band(v, t["low"], t["high"], below_is_bull=False)


def _c_cheap_rich(v, t, ctx):
    return "bullish" if v < t["cheap"] else ("bearish" if v > t["rich"] else "neutral")


def _c_good_bad(v, t, ctx):
    return "bullish" if v > t["good"] else ("bearish" if v < t["bad"] else "neutral")


def _c_good_only(v, t, ctx):
    return "bullish" if v > t["good"] else "neutral"


def _c_analyst(v, t, ctx):
    return "bullish" if v > t["up"] else ("bearish" if v < t["down"] else "neutral")


# ---- catalog: (name, category, value_fn, threshold_key, classify_fn) ------
_CATALOG = [
    ("ma_cross", "trend", _v_ma_cross, "ma_cross", _c_ma_cross),
    ("macd", "trend", _v_macd, "momentum", _c_sign),
    ("rsi", "trend", _v_rsi, "rsi", _c_rsi),
    ("adx", "trend", _v_adx, "adx", _c_adx),
    ("momentum", "trend", _v_momentum, "momentum", _c_momentum),
    ("bollinger_pctb", "volatility", _v_bollinger, "bollinger", _c_bollinger),
    ("stochastic", "volatility", _v_stochastic, "stochastic", _c_stochastic),
    ("pct_52w", "volatility", _v_pct_52w, "pct_52w", _c_pct_52w),
    ("obv_slope", "volatility", _v_obv, "momentum", _c_sign),
    ("atr_pct", "volatility", _v_atr, "bollinger", None),   # context-only
    ("pe", "fundamental", lambda c: _pos(c.fundamentals, "pe"), "pe", _c_cheap_rich),
    ("peg", "fundamental", lambda c: _pos(c.fundamentals, "peg"), "peg", _c_cheap_rich),
    ("pb", "fundamental", lambda c: _pos(c.fundamentals, "pb"), "pb", _c_cheap_rich),
    ("ps", "fundamental", lambda c: _pos(c.fundamentals, "ps"), "ps", _c_cheap_rich),
    ("ev_ebitda", "fundamental", lambda c: _pos(c.fundamentals, "ev_ebitda"),
     "ev_ebitda", _c_cheap_rich),
    ("profit_margin", "fundamental", lambda c: _nz(c.fundamentals, "profit_margin"),
     "profit_margin", _c_good_bad),
    ("roe", "fundamental", lambda c: _nz(c.fundamentals, "roe"), "roe", _c_good_bad),
    ("dividend_yield", "fundamental", lambda c: _pos(c.fundamentals, "dividend_yield"),
     "dividend_yield", _c_good_only),
    ("eps_growth", "fundamental", _v_eps_growth, "eps_growth", _c_good_bad),
    ("rs_spy", "relative", _v_rs_spy, "rs", _c_sign),
    ("rs_sector", "relative", _v_rs_sector, "rs", _c_sign),
    ("analyst", "relative", _v_analyst, "analyst", _c_analyst),
]


def catalog_names() -> list[dict]:
    """Static catalog metadata (name + category) for the API `/catalog`."""
    return [{"name": name, "category": cat} for name, cat, _v, _t, _c in _CATALOG]


def analyze(ctx: IndicatorContext, thresholds: dict) -> dict:
    rows = []
    tally = {"bullish": 0, "bearish": 0, "neutral": 0}
    for name, category, value_fn, thr_key, classify_fn in _CATALOG:
        try:
            value = value_fn(ctx)
        except Exception:                       # noqa: BLE001 — one bad indicator
            value = None
        if value is None:
            flag = "neutral"
        elif classify_fn is None:               # atr_pct: context only
            flag = "neutral"
        else:
            flag = classify_fn(value, thresholds.get(thr_key, {}), ctx)
        tally[flag] += 1
        rows.append({"name": name, "category": category,
                     "value": None if value is None else round(float(value), 4),
                     "flag": flag})
    return {"indicators": rows, "tally": tally}
