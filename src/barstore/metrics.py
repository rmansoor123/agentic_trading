"""Metric computation — one registry, every metric the horizon registry declares.

Pure: takes a ticker's bars plus its securities row and returns a flat dict of values.
No IO, no config, no store access. `None` means "not computable for this ticker" and is
never silently coerced to zero — a missing fundamental and a fundamental of zero are
different facts, and conflating them is what let sparse names score as average.

Adding a metric means adding one entry here and naming it on a Horizon. There is no
third place to update, and `test_metrics.py` asserts every declared metric resolves.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .indicators import technical as T
from .indicators import shortterm as S
from .indicators import professional as P
from .indicators.relative import rel_strength, window_return
from .scoring import factors as F

_RS_WINDOW = 63


@dataclass
class MetricInput:
    """Everything needed to compute one ticker's metrics at one point in time."""
    ticker: str
    bars: pd.DataFrame                      # daily OHLCV, oldest first
    security: dict = field(default_factory=dict)
    bench_return: float | None = None       # benchmark trailing 63d return
    sector_return: float | None = None      # sector-peer average 63d return
    industry_return: float | None = None    # industry-peer average — finer than sector
    bench_closes: "pd.Series | None" = None  # benchmark price series, for beta

    @property
    def closes(self) -> pd.Series:
        return pd.Series(self.bars["close"], dtype="float64")

    @property
    def highs(self) -> pd.Series:
        return pd.Series(self.bars["high"], dtype="float64")

    @property
    def lows(self) -> pd.Series:
        return pd.Series(self.bars["low"], dtype="float64")

    @property
    def volumes(self) -> pd.Series:
        return pd.Series(self.bars["volume"], dtype="float64")


def _sma(closes: pd.Series, n: int) -> float | None:
    return float(closes.tail(n).mean()) if len(closes) >= n else None


def _last(s: pd.Series) -> float | None:
    return float(s.iloc[-1]) if len(s) else None


# Ratio metrics where zero is not a real value but a "missing" sentinel from the
# vendor. 552 of 1,905 names carry pe == 0 with none negative, i.e. loss-makers are
# stored as zero rather than null. Left as-is, a zero P/E reads as infinite earnings
# yield and every loss-making company ranks as the cheapest stock in the universe.
# Zero IS meaningful for dividend_yield (most companies pay none) and for
# roe/profit_margin (a genuinely break-even company), so those are excluded.
_ZERO_IS_MISSING = ("pe", "pb", "ps", "peg", "ev_ebitda")


def _sec(m: MetricInput, key: str) -> float | None:
    v = m.security.get(key)
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if key in _ZERO_IS_MISSING and float(v) == 0.0:
        return None
    return v


def _levels(m: MetricInput, key: str) -> float | None:
    lv = S.prior_day_levels(m.bars)
    return lv[key] if lv else None


def _gap(m: MetricInput, key: str) -> float | None:
    st = S.gap_stats(m.bars)
    return st[key] if st else None


# name -> callable(MetricInput) -> value. Kept flat and explicit on purpose: the
# indirection cost of a cleverer scheme is not worth it at ~50 entries.
METRIC_FNS = {
    # ---- universal / context ----------------------------------------
    "close":            lambda m: _last(m.closes),
    "atr_pct":          lambda m: T.atr_pct(m.highs, m.lows, m.closes),
    "adr_pct":          lambda m: S.average_daily_range_pct(m.bars),
    "dollar_volume":    lambda m: (_last(m.closes) or 0) * float(m.volumes.tail(20).mean())
                                  if len(m.volumes) >= 20 else None,
    "market_cap":       lambda m: _sec(m, "market_cap"),
    "sector":           lambda m: m.security.get("sector"),

    # ---- short-horizon returns (buckets 2-3) -------------------------
    "ret_1d":           lambda m: S.trailing_return(m.closes, 1),
    "ret_2d":           lambda m: S.trailing_return(m.closes, 2),
    "ret_3d":           lambda m: S.trailing_return(m.closes, 3),
    "ret_5d":           lambda m: S.trailing_return(m.closes, 5),
    "ret_10d":          lambda m: S.trailing_return(m.closes, 10),

    # ---- one-bar structure (bucket 2) --------------------------------
    "clv":              lambda m: S.close_location_value(
                                    float(m.highs.iloc[-1]), float(m.lows.iloc[-1]),
                                    float(m.closes.iloc[-1])) if len(m.bars) else None,
    "day_streak":       lambda m: S.day_streak(m.closes),

    # ---- pullback / compression (bucket 3) ---------------------------
    "pullback_20d":     lambda m: S.pullback_from_high(m.closes, 20),
    "range_contraction": lambda m: S.range_contraction(m.highs, m.lows, 5, 20,
                                                       closes=m.closes),
    "volume_dryup":     lambda m: S.volume_dryup(m.volumes, 5, 20),
    "swing_low_10":     lambda m: float(m.lows.tail(10).min()) if len(m.lows) >= 10 else None,
    "high_20":          lambda m: float(m.closes.tail(20).max()) if len(m.closes) >= 20 else None,

    # ---- gaps (buckets 1-2) ------------------------------------------
    "gap_pct":          lambda m: S.gap_pct(float(m.closes.iloc[-2]),
                                            float(m.bars["open"].iloc[-1]))
                                  if len(m.bars) >= 2 else None,
    "gap_rate":         lambda m: _gap(m, "gap_rate"),
    "gap_continuation": lambda m: _gap(m, "continuation_rate"),
    "pdh":              lambda m: _levels(m, "pdh"),
    "pdl":              lambda m: _levels(m, "pdl"),
    "pdc":              lambda m: _levels(m, "pdc"),

    # ---- oscillators -------------------------------------------------
    "rsi":              lambda m: T.rsi(m.closes),
    "stochastic":       lambda m: (T.stochastic(m.highs, m.lows, m.closes) or {}).get("k"),
    "bollinger_pctb":   lambda m: T.bollinger_pctb(m.closes),
    "obv_slope":        lambda m: T.obv_slope(m.closes, m.volumes),

    # ---- trend -------------------------------------------------------
    "macd":             lambda m: (T.macd(m.closes) or {}).get("hist"),
    "adx":              lambda m: T.adx(m.highs, m.lows, m.closes),
    "ma_cross":         lambda m: (T.ma_cross(m.closes) or {}).get("spread_pct"),
    "ma50":             lambda m: _sma(m.closes, 50),
    "ma200":            lambda m: _sma(m.closes, 200),
    "trend_template":   lambda m: F.trend_template(m.closes),
    "pct_52w":          lambda m: T.pct_52w(m.closes),

    # ---- momentum ----------------------------------------------------
    "mom_21":           lambda m: T.momentum(m.closes, window=21),
    "mom_63":           lambda m: T.momentum(m.closes, window=63),
    "mom_126":          lambda m: T.momentum(m.closes, window=126),
    "mom_12_1":         lambda m: F.mom_12_1(m.closes),

    # ---- relative strength -------------------------------------------
    "rs_spy":           lambda m: (rel_strength(window_return(m.closes, _RS_WINDOW),
                                                m.bench_return)
                                   if window_return(m.closes, _RS_WINDOW) is not None
                                   and m.bench_return is not None else None),
    "rs_sector":        lambda m: (rel_strength(window_return(m.closes, _RS_WINDOW),
                                                m.sector_return)
                                   if window_return(m.closes, _RS_WINDOW) is not None
                                   and m.sector_return is not None else None),

    # ---- risk (professional set, added 2026-09-08) --------------------
    "beta":             lambda m: (P.beta(m.closes, m.bench_closes)
                                   if m.bench_closes is not None else None),
    "realized_vol":     lambda m: P.realized_vol(m.closes),
    "vol_percentile":   lambda m: P.vol_percentile(m.closes),
    "downside_vol":     lambda m: P.downside_vol(m.closes),
    "max_drawdown":     lambda m: P.max_drawdown(m.closes),
    "drawdown_from_high": lambda m: P.drawdown_from_high(m.closes),

    # ---- trend quality -----------------------------------------------
    "trend_slope":      lambda m: (P.trend_slope_r2(m.closes) or {}).get("slope"),
    "trend_r2":         lambda m: (P.trend_slope_r2(m.closes) or {}).get("r2"),
    "ma200_slope":      lambda m: P.ma_slope(m.closes, 200),
    "plus_di":          lambda m: (P.directional_index(m.highs, m.lows, m.closes) or {}).get("plus_di"),
    "minus_di":         lambda m: (P.directional_index(m.highs, m.lows, m.closes) or {}).get("minus_di"),
    "di_spread":        lambda m: (P.directional_index(m.highs, m.lows, m.closes) or {}).get("di_spread"),

    # ---- volatility structure ----------------------------------------
    "bb_width":         lambda m: P.bollinger_width(m.closes),
    "squeeze_pct":      lambda m: P.squeeze_percentile(m.closes),

    # ---- money flow ---------------------------------------------------
    "mfi":              lambda m: P.money_flow_index(m.highs, m.lows, m.closes, m.volumes),
    "cmf":              lambda m: P.chaikin_money_flow(m.highs, m.lows, m.closes, m.volumes),
    "up_down_vol":      lambda m: P.up_down_volume_ratio(m.closes, m.volumes),

    # ---- liquidity ----------------------------------------------------
    "amihud":           lambda m: P.amihud_illiquidity(m.closes, m.volumes),
    "turnover":         lambda m: P.turnover(m.volumes, _sec(m, "shares_outstanding")),

    # ---- structure ----------------------------------------------------
    "dist_52w_high":    lambda m: (P.distance_from_52w(m.closes) or {}).get("to_high"),
    "dist_52w_low":     lambda m: (P.distance_from_52w(m.closes) or {}).get("to_low"),
    "higher_highs":     lambda m: P.higher_high_count(m.highs, m.lows),
    "rs_industry":      lambda m: (rel_strength(window_return(m.closes, _RS_WINDOW),
                                                m.industry_return)
                                   if window_return(m.closes, _RS_WINDOW) is not None
                                   and m.industry_return is not None else None),

    # ---- fundamentals (buckets 5-7) ----------------------------------
    "pe":               lambda m: _sec(m, "pe"),
    "pb":               lambda m: _sec(m, "pb"),
    "ps":               lambda m: _sec(m, "ps"),
    "peg":              lambda m: _sec(m, "peg"),
    "ev_ebitda":        lambda m: _sec(m, "ev_ebitda"),
    "roe":              lambda m: _sec(m, "roe"),
    "profit_margin":    lambda m: _sec(m, "profit_margin"),
    "dividend_yield":   lambda m: _sec(m, "dividend_yield"),
    "eps_growth":       lambda m: _eps_growth(m),
    "analyst":          lambda m: _analyst_upside(m),
}


def _eps_growth(m: MetricInput) -> float | None:
    eps, est = _sec(m, "eps"), _sec(m, "eps_est_next_year")
    if not eps or est is None or float(eps) == 0:
        return None
    return (float(est) - float(eps)) / abs(float(eps))


def _analyst_upside(m: MetricInput) -> float | None:
    tgt, px = _sec(m, "analyst_target"), _last(m.closes)
    if tgt is None or not px:
        return None
    return float(tgt) / px - 1.0


def compute(m: MetricInput, names) -> dict:
    """Compute `names` for one ticker. Unknown names raise; failures yield None.

    A metric that throws must not take down a 1,900-ticker precompute, but an unknown
    metric name is a registry bug and should surface immediately.
    """
    out = {}
    for n in names:
        fn = METRIC_FNS.get(n)
        if fn is None:
            raise KeyError(f"no computation registered for metric {n!r}")
        try:
            out[n] = fn(m)
        except Exception:                          # noqa: BLE001 — one bad ticker only
            out[n] = None
    return out


def unregistered(names) -> tuple[str, ...]:
    """Names with no computation — used to assert the registry covers the horizons."""
    return tuple(n for n in names if n not in METRIC_FNS)
