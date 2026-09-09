"""Horizon registry — the single source of truth for buckets and what each one needs.

This is the plan, expressed as code rather than a document, so it cannot drift from the
implementation. Everything downstream reads it: the metric precompute derives its work
list from `required_metrics()`, setup detection reads `method`, trade construction reads
`stop_atr`, and the evidence ledger reads `eval_points`.

Boundaries are TRADING DAYS, half-open `[min_days, max_days)`, so no holding period
falls in two buckets. Calendar equivalents are display-only (ratio ~0.69).

Design notes that matter:

* `method` differs by horizon on purpose. Short horizons are pattern recognition —
  a name either shows a setup or it does not — while long horizons are genuinely
  cross-sectional ranking on persistent characteristics. Applying a composite score
  to a 3-day trade is what produced outlier-driven leads; applying setup detection to
  a 6-month value thesis would be equally wrong.

* The same metric appears in several buckets with different meaning. `rsi` is a
  mean-reversion signal at bucket 2 and a trend-strength filter at bucket 4. The
  registry records WHICH metrics a bucket needs; the setup or model decides what the
  value means. Conflating those two things is what made the old composite cancel
  itself out.

* `stop_atr` comes from the style table: the risks a trade carries scale with how long
  it is held, so stop width scales with horizon.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Metrics every bucket needs — for sizing, normalisation and gating, never as alpha.
UNIVERSAL_METRICS: tuple[str, ...] = (
    "atr_pct", "adr_pct", "dollar_volume", "market_cap", "sector", "close",
    # Risk and liquidity context, added 2026-09-08. Every bucket needs these for the
    # same reason it needs ATR: they make a threshold interpretable. Beta says whether
    # a move was the market's or the name's; realised vol is what risk models use
    # (ATR is a mean of RANGES and includes gaps, which is a different quantity);
    # amihud and turnover say how much price impact a position will actually cause.
    "beta", "realized_vol", "vol_percentile", "amihud", "turnover",
    "drawdown_from_high",
)

# The standard quant measurement grid, in trading days. Every lead is evaluated at
# every point regardless of which bucket issued it, so the data can tell us where a
# signal actually works rather than us assuming.
MEASUREMENT_GRID: tuple[int, ...] = (1, 5, 21, 63, 126, 252)


@dataclass(frozen=True)
class Horizon:
    id: int
    name: str
    label: str
    min_days: int
    max_days: int | None          # exclusive; None = open-ended
    style: str
    engine: str                   # "batch" | "intraday"
    method: str                   # "setup" | "composite"
    stop_atr: tuple[float, float]
    metrics: tuple[str, ...] = ()
    note: str = ""

    @property
    def calendar_label(self) -> str:
        return self.label

    def contains(self, trading_days: int) -> bool:
        if trading_days < self.min_days:
            return False
        return self.max_days is None or trading_days < self.max_days

    def required_metrics(self) -> tuple[str, ...]:
        seen, out = set(), []
        for m in (*UNIVERSAL_METRICS, *self.metrics):
            if m not in seen:
                seen.add(m)
                out.append(m)
        return tuple(out)


HORIZONS: tuple[Horizon, ...] = (
    Horizon(
        id=0, name="scalp", label="minutes–hours",
        min_days=0, max_days=1, style="scalp",
        engine="intraday", method="setup", stop_atr=(0.1, 0.5),
        metrics=("vwap", "cum_delta", "rvol", "volume_profile", "opening_range"),
        note="Needs tick capture and the volume-by-time curve. Not buildable yet.",
    ),
    Horizon(
        id=1, name="day_trade", label="1 session",
        min_days=0, max_days=1, style="day",
        engine="intraday", method="setup", stop_atr=(0.3, 0.8),
        metrics=("vwap", "rvol", "opening_range", "gap_pct", "gap_rate",
                 "gap_continuation", "pdh", "pdl", "pdc", "pivots", "rs_spy_intraday"),
        note="Blocked on the 1-minute history ingest (volume-by-time curve).",
    ),
    Horizon(
        id=2, name="overnight", label="1–3 days",
        min_days=1, max_days=2, style="overnight",
        engine="batch", method="setup", stop_atr=(1.0, 1.5),
        metrics=("ret_1d", "ret_2d", "ret_3d", "clv", "day_streak",
                 "rsi", "stochastic", "bollinger_pctb", "obv_slope",
                 "gap_pct", "gap_rate", "gap_continuation", "pdh", "pdl", "pdc",
                 "ma50", "ma200", "ma_cross", "swing_low_10", "high_20",
                 "mfi", "cmf", "up_down_vol"),
        note="Short-term reversal and strong-close continuation. Data complete.",
    ),
    Horizon(
        id=3, name="micro_swing", label="3–10 days",
        min_days=2, max_days=7, style="swing", stop_atr=(1.5, 2.5),
        engine="batch", method="setup",
        metrics=("ret_5d", "ret_10d", "pullback_20d", "range_contraction",
                 "volume_dryup", "rsi", "macd", "adx", "ma_cross", "ma50", "ma200",
                 "swing_low_10", "high_20", "rs_spy", "rs_sector",
                 "bb_width", "squeeze_pct", "mfi", "cmf", "trend_r2"),
        note="Pullback-in-uptrend, breakout-from-contraction. Data complete; BUILT.",
    ),
    Horizon(
        id=4, name="swing", label="10–30 days",
        min_days=7, max_days=21, style="swing", stop_atr=(1.5, 2.5),
        engine="batch", method="setup",
        metrics=("mom_21", "mom_63", "macd", "ma_cross", "adx", "trend_template",
                 "rs_spy", "rs_sector", "pct_52w", "pullback_20d", "ma50", "ma200",
                 "range_contraction", "volume_dryup", "obv_slope", "clv",
                 "swing_low_10", "high_20",
                 "trend_slope", "trend_r2", "di_spread", "plus_di", "minus_di",
                 "squeeze_pct", "cmf", "rs_industry", "dist_52w_high",
                 "dist_52w_low", "higher_highs"),
        note="Momentum continuation, base breakout.",
    ),
    Horizon(
        id=5, name="position", label="30–90 days",
        min_days=21, max_days=63, style="position", stop_atr=(2.0, 4.0),
        engine="batch", method="composite",
        metrics=("mom_12_1", "mom_63", "mom_126", "trend_template", "rs_spy",
                 "rs_sector", "pct_52w", "roe", "profit_margin", "eps_growth",
                 "analyst", "trend_slope", "trend_r2", "ma200_slope", "rs_industry",
                 "max_drawdown", "downside_vol"),
        note="Classic cross-sectional factor horizon. Strongest published evidence.",
    ),
    Horizon(
        id=6, name="extended_position", label="90 days – 6 months",
        min_days=63, max_days=126, style="position", stop_atr=(2.0, 4.0),
        engine="batch", method="composite",
        metrics=("mom_126", "mom_12_1", "trend_template", "rs_spy", "roe",
                 "profit_margin", "eps_growth", "pe", "pb", "analyst",
                 "trend_r2", "ma200_slope", "max_drawdown", "downside_vol"),
        note="Momentum plus quality and profitability.",
    ),
    Horizon(
        id=7, name="investment", label="6 months+",
        min_days=126, max_days=None, style="investment", stop_atr=(3.0, 6.0),
        engine="batch", method="composite",
        metrics=("pe", "pb", "ps", "peg", "ev_ebitda", "roe", "profit_margin",
                 "eps_growth", "dividend_yield", "analyst", "mom_126",
                 "max_drawdown", "downside_vol", "trend_r2"),
        note="Value and quality dominate; momentum decays out.",
    ),
)

_BY_ID = {h.id: h for h in HORIZONS}
_BY_NAME = {h.name: h for h in HORIZONS}


def get(key: int | str) -> Horizon:
    """Look a horizon up by id or name. Raises KeyError on an unknown key."""
    if isinstance(key, int):
        return _BY_ID[key]
    return _BY_NAME[key]


def batch_horizons() -> tuple[Horizon, ...]:
    """Horizons served by the nightly batch — everything except the intraday engine."""
    return tuple(h for h in HORIZONS if h.engine == "batch")


def bucket_for(trading_days: int) -> Horizon | None:
    """The horizon whose half-open range contains `trading_days`."""
    for h in HORIZONS:
        if h.engine == "batch" and h.contains(trading_days):
            return h
    return None


def required_metrics(horizons=None) -> tuple[str, ...]:
    """Union of every metric the given horizons need, in declaration order.

    The nightly precompute derives its work list from this, so adding a metric to a
    horizon is enough to get it computed — there is no second place to update.
    """
    hs = horizons if horizons is not None else HORIZONS
    seen, out = set(), []
    for h in hs:
        for m in h.required_metrics():
            if m not in seen:
                seen.add(m)
                out.append(m)
    return tuple(out)
