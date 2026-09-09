"""The vectorised panel metrics must equal the pointwise ones they stand in for.

calibration.add_professional reimplements indicators.professional as grouped rolling
operations so IC can be measured across years instead of one ticker at a time. Two
implementations of one definition is exactly the arrangement that has silently drifted
here before — a `ddof` default, a tie convention, a dict key — and every instance was
invisible until a downstream number looked wrong for an unrelated reason.

This pins them together. A metric added to the panel without a matching entry here is
also a failure, so the check cannot be outgrown by new columns.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.calibration import build_panel, add_professional, PROFESSIONAL_FACTORS
from barstore.indicators import professional as P


def _synthetic(n=700, seed=7):
    """Two tickers with different volatility and drift, plus a benchmark."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2022-01-03", periods=n).strftime("%Y-%m-%d")
    frames = []
    for t, drift, vol in (("AAA", 0.0004, 0.018), ("BBB", -0.0002, 0.030)):
        r = rng.normal(drift, vol, n)
        close = 100 * np.exp(np.cumsum(r))
        rng_intra = np.abs(rng.normal(0, 0.01, n)) * close
        frames.append(pd.DataFrame({
            "ticker": t, "date": dates, "close": close,
            "open": close * (1 + rng.normal(0, 0.003, n)),
            "high": close + rng_intra, "low": close - rng_intra,
            "volume": rng.integers(1_000_000, 9_000_000, n).astype("float64"),
        }))
    bars = pd.concat(frames, ignore_index=True)
    br = rng.normal(0.0003, 0.011, n)
    bench = pd.DataFrame({"date": dates, "close": 400 * np.exp(np.cumsum(br))})
    return bars, bench


# metric -> how to compute it pointwise from one ticker's history
POINTWISE = {
    "realized_vol":         lambda g, b: P.realized_vol(g["close"]),
    "vol_percentile":       lambda g, b: P.vol_percentile(g["close"]),
    "downside_vol":         lambda g, b: P.downside_vol(g["close"]),
    "drawdown_from_high":   lambda g, b: P.drawdown_from_high(g["close"]),
    "dist_52w_high":        lambda g, b: P.drawdown_from_high(g["close"]),
    "dist_52w_low":         lambda g, b: (P.distance_from_52w(g["close"]) or {}).get("to_low"),
    "trend_slope":          lambda g, b: (P.trend_slope_r2(g["close"]) or {}).get("slope"),
    "trend_r2":             lambda g, b: (P.trend_slope_r2(g["close"]) or {}).get("r2"),
    "ma_slope":             lambda g, b: P.ma_slope(g["close"]),
    "plus_di":              lambda g, b: (P.directional_index(g["high"], g["low"], g["close"]) or {}).get("plus_di"),
    "minus_di":             lambda g, b: (P.directional_index(g["high"], g["low"], g["close"]) or {}).get("minus_di"),
    "di_spread":            lambda g, b: (P.directional_index(g["high"], g["low"], g["close"]) or {}).get("di_spread"),
    "bollinger_width":      lambda g, b: P.bollinger_width(g["close"]),
    "squeeze_percentile":   lambda g, b: P.squeeze_percentile(g["close"]),
    "money_flow_index":     lambda g, b: P.money_flow_index(g["high"], g["low"], g["close"], g["volume"]),
    "chaikin_money_flow":   lambda g, b: P.chaikin_money_flow(g["high"], g["low"], g["close"], g["volume"]),
    "up_down_volume_ratio": lambda g, b: P.up_down_volume_ratio(g["close"], g["volume"]),
    "amihud":               lambda g, b: P.amihud_illiquidity(g["close"], g["volume"]),
    "beta":                 lambda g, b: P.beta(g["close"], b["close"]),
}


@pytest.fixture(scope="module")
def panel_and_bars():
    bars, bench = _synthetic()
    panel = add_professional(build_panel(bars, min_bars=260), bench)
    return panel, bars, bench


@pytest.mark.parametrize("metric", sorted(POINTWISE))
def test_vectorised_matches_pointwise(metric, panel_and_bars):
    panel, bars, bench = panel_and_bars
    checked = 0
    for t in bars["ticker"].unique():
        g = bars[bars["ticker"] == t].sort_values("date").reset_index(drop=True)
        last = g["date"].iloc[-1]
        want = POINTWISE[metric](g, bench[bench["date"] <= last])
        row = panel[(panel["ticker"] == t) & (panel["date"] == last)]
        assert len(row) == 1, f"{metric}: {t} missing from panel at {last}"
        got = row[metric].iloc[0]
        if want is None:
            continue
        assert not pd.isna(got), f"{metric} is null for {t} where pointwise gives {want}"
        # beta is the one intentional difference: the pointwise version aligns the two
        # return series by COUNT (last n of each), the panel merges them by DATE. They
        # agree whenever the benchmark is current, which is the only state worth having.
        tol = 0.02 if metric == "beta" else 1e-6
        assert abs(got - want) <= tol * max(abs(want), 1e-9), \
            f"{metric} for {t}: panel={got!r} pointwise={want!r}"
        checked += 1
    assert checked, f"{metric} was never actually compared"


def test_every_panel_factor_is_covered():
    """A new PROFESSIONAL_FACTORS entry must arrive with a pointwise counterpart."""
    missing = set(PROFESSIONAL_FACTORS) - set(POINTWISE)
    assert not missing, f"panel factors with no agreement test: {sorted(missing)}"


def test_panel_factors_are_scalar_columns():
    """Guards the dict-valued-metric bug: trend_slope_r2 and directional_index each
    return a dict, and storing one whole would break every consumer that floats it."""
    bars, bench = _synthetic(n=400)
    panel = add_professional(build_panel(bars, min_bars=260), bench)
    for f in PROFESSIONAL_FACTORS:
        assert f in panel.columns, f"{f} declared but not produced by add_professional"
        assert pd.api.types.is_numeric_dtype(panel[f]), f"{f} is not numeric"
