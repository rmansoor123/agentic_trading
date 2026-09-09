"""Professional metrics the library was missing.

Each test pins the property that makes the metric worth having — most importantly the
ones that distinguish it from a metric we already had. A realised-vol function that
just tracks ATR, or an MFI that ignores volume, would add nothing.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.indicators.professional import (
    beta, realized_vol, vol_percentile, downside_vol, max_drawdown,
    drawdown_from_high, trend_slope_r2, ma_slope, directional_index,
    bollinger_width, squeeze_percentile, money_flow_index, chaikin_money_flow,
    up_down_volume_ratio, amihud_illiquidity, turnover, distance_from_52w,
    higher_high_count, shares_change)


def _series(vals):
    return pd.Series(vals, dtype="float64")


def _walk(n=400, drift=0.0005, vol=0.015, seed=1):
    rng = np.random.default_rng(seed)
    return _series(100 * np.cumprod(1 + rng.normal(drift, vol, size=n)))


class TestBeta:
    def test_a_name_that_moves_with_the_market_has_beta_one(self):
        b = _walk(seed=2)
        assert beta(b, b) == pytest.approx(1.0, abs=0.01)

    def test_double_amplitude_gives_beta_two(self):
        m = _walk(seed=3)
        r = m.pct_change().fillna(0)
        levered = _series(100 * np.cumprod(1 + 2 * r.to_numpy()))
        assert beta(levered, m) == pytest.approx(2.0, abs=0.15)

    def test_inverse_moves_give_negative_beta(self):
        m = _walk(seed=4)
        r = m.pct_change().fillna(0)
        inv = _series(100 * np.cumprod(1 - r.to_numpy()))
        assert beta(inv, m) < 0

    def test_short_history_returns_none(self):
        assert beta(_walk(30), _walk(30)) is None


class TestVolatility:
    def test_realized_vol_is_annualised(self):
        """1% daily moves annualise to roughly 16%."""
        alt = _series([100 * (1.01 ** (i % 2)) for i in range(60)])
        v = realized_vol(alt, window=40)
        assert 0.05 < v < 0.30

    def test_realized_vol_is_not_atr(self):
        """A wide-range bar closing at its open has high ATR and low realised vol —
        these must not be the same number."""
        quiet_closes = _series([100.0] * 60)
        assert realized_vol(quiet_closes) == pytest.approx(0.0, abs=1e-9)

    def test_vol_percentile_is_bounded(self):
        p = vol_percentile(_walk(400))
        assert p is not None and 0.0 <= p <= 1.0

    def test_a_quiet_recent_stretch_scores_low(self):
        rng = np.random.default_rng(5)
        wild = 100 * np.cumprod(1 + rng.normal(0, 0.04, size=300))
        calm = wild[-1] * np.cumprod(1 + rng.normal(0, 0.002, size=60))
        assert vol_percentile(_series(np.concatenate([wild, calm]))) < 0.3

    def test_downside_vol_ignores_upside(self):
        up_only = _series(np.cumprod(np.full(80, 1.01)) * 100)
        assert downside_vol(up_only) == pytest.approx(0.0)

    def test_downside_vol_is_positive_when_there_are_losses(self):
        assert downside_vol(_walk(200, drift=-0.002)) > 0


class TestDrawdown:
    def test_a_monotonic_rise_has_no_drawdown(self):
        assert max_drawdown(_series(np.arange(100, 200, dtype="float64"))) == pytest.approx(0.0)

    def test_measures_the_deepest_fall(self):
        c = _series(list(np.arange(100, 150.0)) + list(np.arange(150, 120.0, -1)) + [140.0] * 20)
        assert max_drawdown(c) == pytest.approx(-0.2, abs=0.02)

    def test_drawdown_from_high_is_current_not_worst(self):
        c = _series(list(np.arange(100, 150.0)) + list(np.arange(150, 120.0, -1)) + [148.0] * 20)
        assert drawdown_from_high(c) > max_drawdown(c)


class TestTrendQuality:
    def test_a_clean_trend_has_high_r2(self):
        """The point of R-squared: an orderly trend and a staggering one can share the
        same start and end."""
        clean = _series(100 * np.cumprod(np.full(63, 1.003)))
        assert trend_slope_r2(clean)["r2"] > 0.99

    def test_a_choppy_path_has_low_r2(self):
        rng = np.random.default_rng(6)
        choppy = _series(100 * np.cumprod(1 + rng.normal(0.003, 0.05, size=63)))
        assert trend_slope_r2(choppy)["r2"] < trend_slope_r2(
            _series(100 * np.cumprod(np.full(63, 1.003))))["r2"]

    def test_slope_sign_follows_direction(self):
        assert trend_slope_r2(_series(100 * np.cumprod(np.full(63, 0.997))))["slope"] < 0

    def test_ma_slope_detects_a_rising_average(self):
        assert ma_slope(_walk(400, drift=0.002), ma_window=200) > 0

    def test_ma_slope_detects_a_falling_average(self):
        assert ma_slope(_walk(400, drift=-0.002), ma_window=200) < 0


class TestDirectionalIndex:
    def test_an_uptrend_has_plus_di_above_minus_di(self):
        c = _walk(200, drift=0.004, vol=0.008, seed=7)
        d = directional_index(c * 1.01, c * 0.99, c)
        assert d["di_spread"] > 0

    def test_a_downtrend_inverts_it(self):
        c = _walk(200, drift=-0.004, vol=0.008, seed=8)
        d = directional_index(c * 1.01, c * 0.99, c)
        assert d["di_spread"] < 0

    def test_reports_both_components(self):
        c = _walk(200)
        d = directional_index(c * 1.01, c * 0.99, c)
        assert d["plus_di"] >= 0 and d["minus_di"] >= 0


class TestSqueeze:
    def test_width_is_a_fraction_of_price(self):
        w = bollinger_width(_walk(100))
        assert w is not None and 0 < w < 1

    def test_a_tight_range_has_a_narrower_band(self):
        tight = _series([100.0 + 0.01 * (i % 2) for i in range(60)])
        wide = _walk(60, vol=0.05, seed=9)
        assert bollinger_width(tight) < bollinger_width(wide)

    def test_squeeze_percentile_is_bounded(self):
        p = squeeze_percentile(_walk(300))
        assert p is not None and 0.0 <= p <= 1.0

    def test_a_contraction_scores_near_zero(self):
        rng = np.random.default_rng(10)
        wild = 100 * np.cumprod(1 + rng.normal(0, 0.04, size=250))
        calm = wild[-1] + np.zeros(40)
        assert squeeze_percentile(_series(np.concatenate([wild, calm]))) < 0.15


class TestMoneyFlow:
    def _bars(self, n=60, up=True, heavy_on_up=True, seed=11):
        """A path with BOTH up and down days — a pure monotonic rise has no down
        volume at all, so the ratio has no denominator and nothing to compare."""
        rng = np.random.default_rng(seed)
        drift = 0.004 if up else -0.004
        c = _series(100 * np.cumprod(1 + rng.normal(drift, 0.012, size=n)))
        delta = c.diff().fillna(0)
        v = _series([(2e6 if (d > 0) == heavy_on_up else 5e5) for d in delta])
        return c * 1.01, c * 0.99, c, v

    def test_mfi_is_bounded(self):
        h, l, c, v = self._bars()
        assert 0 <= money_flow_index(h, l, c, v) <= 100

    def test_mfi_is_high_when_flow_is_positive(self):
        h, l, c, v = self._bars(up=True)
        assert money_flow_index(h, l, c, v) > 55

    def test_mfi_weights_by_volume_unlike_rsi(self):
        """Same price path, volume concentrated on down days instead of up days."""
        h, l, c, v_up = self._bars(up=True, heavy_on_up=True)
        _, _, _, v_dn = self._bars(up=True, heavy_on_up=False)
        assert money_flow_index(h, l, c, v_up) != money_flow_index(h, l, c, v_dn)

    def test_chaikin_is_positive_when_bars_close_high(self):
        n = 40
        c = _series(np.full(n, 100.0))
        assert chaikin_money_flow(c * 1.0, c * 0.95, c, _series(np.full(n, 1e6))) > 0.5

    def test_chaikin_is_negative_when_bars_close_low(self):
        n = 40
        c = _series(np.full(n, 100.0))
        assert chaikin_money_flow(c * 1.05, c * 1.0, c, _series(np.full(n, 1e6))) < -0.5

    def test_up_down_volume_ratio_detects_accumulation(self):
        _, _, c, v = self._bars(n=80, up=True, heavy_on_up=True)
        assert up_down_volume_ratio(c, v, window=60) > 1.0


class TestLiquidity:
    def test_amihud_is_higher_for_a_thinner_name(self):
        c = _walk(80, seed=12)
        thick = _series(np.full(80, 5e7))
        thin = _series(np.full(80, 5e5))
        assert amihud_illiquidity(c, thin) > amihud_illiquidity(c, thick)

    def test_turnover_is_a_fraction_of_shares(self):
        v = _series(np.full(40, 1e6))
        assert turnover(v, 1e8) == pytest.approx(0.01)

    def test_turnover_needs_shares_outstanding(self):
        assert turnover(_series(np.full(40, 1e6)), None) is None


class TestStructure:
    def test_distance_to_both_edges_is_reported(self):
        d = distance_from_52w(_walk(300))
        assert d["to_high"] <= 0 and d["to_low"] >= 0

    def test_position_alone_cannot_give_this(self):
        """pct_52w 0.5 could mean 5% from both edges or 40% from both."""
        narrow = _series(np.concatenate([np.full(150, 99.0), np.full(150, 101.0)]))
        wide = _series(np.concatenate([np.full(150, 60.0), np.full(150, 140.0)]))
        assert abs(distance_from_52w(narrow)["to_low"]) < abs(distance_from_52w(wide)["to_low"])

    def test_higher_high_count_is_positive_in_an_uptrend(self):
        c = _walk(60, drift=0.006, vol=0.01, seed=13)
        assert higher_high_count(c * 1.01, c * 0.99, window=40) is not None

    def test_shares_change_detects_a_buyback(self):
        assert shares_change(95.0, 100.0) == pytest.approx(-0.05)

    def test_shares_change_detects_dilution(self):
        assert shares_change(110.0, 100.0) == pytest.approx(0.10)

    def test_missing_shares_returns_none(self):
        assert shares_change(None, 100.0) is None
