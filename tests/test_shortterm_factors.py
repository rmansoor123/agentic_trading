"""Short-horizon factors — the signals buckets 0-3 need and the system had none of.

Before this module the shortest return window anywhere was 21 days (config
`momentum.horizons`), and the shortest lookback of any kind was 14 (RSI/ATR period).
Buckets 2 (1-3d) and 3 (3-10d) are driven by short-horizon return behaviour, so they
had no signals matched to their horizon at all.

Everything here is pure and computed from daily OHLCV. Intraday-only constructs
(volume-by-time curve, VWAP, cumulative delta) are NOT here — they need tick data.
"""
import pandas as pd
import pytest

from barstore.indicators.shortterm import (trailing_return, close_location_value,
                                           day_streak, gap_pct, average_daily_range_pct,
                                           prior_day_levels, floor_pivots,
                                           pullback_from_high, range_contraction,
                                           volume_dryup, atr_distance, gap_stats)


def _bars(rows):
    return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])


class TestTrailingReturn:
    def test_one_day_return(self):
        assert trailing_return(pd.Series([100.0, 110.0]), 1) == pytest.approx(0.10)

    def test_multi_day_return(self):
        assert trailing_return(pd.Series([100.0, 105.0, 110.0, 121.0]), 3) == pytest.approx(0.21)

    def test_insufficient_history_returns_none(self):
        assert trailing_return(pd.Series([100.0]), 5) is None

    def test_zero_base_returns_none(self):
        assert trailing_return(pd.Series([0.0, 10.0]), 1) is None

    def test_negative_return(self):
        assert trailing_return(pd.Series([100.0, 90.0]), 1) == pytest.approx(-0.10)


class TestCloseLocationValue:
    def test_close_at_high_is_plus_one(self):
        assert close_location_value(110.0, 100.0, 110.0) == pytest.approx(1.0)

    def test_close_at_low_is_minus_one(self):
        assert close_location_value(110.0, 100.0, 100.0) == pytest.approx(-1.0)

    def test_close_at_midpoint_is_zero(self):
        assert close_location_value(110.0, 100.0, 105.0) == pytest.approx(0.0)

    def test_zero_range_returns_none(self):
        assert close_location_value(100.0, 100.0, 100.0) is None


class TestDayStreak:
    def test_consecutive_up_days_are_positive(self):
        assert day_streak(pd.Series([100.0, 101.0, 102.0, 103.0])) == 3

    def test_consecutive_down_days_are_negative(self):
        assert day_streak(pd.Series([100.0, 99.0, 98.0])) == -2

    def test_streak_stops_at_reversal(self):
        assert day_streak(pd.Series([100.0, 90.0, 101.0, 102.0])) == 2

    def test_unchanged_close_breaks_the_streak(self):
        assert day_streak(pd.Series([100.0, 101.0, 101.0])) == 0

    def test_single_bar_has_no_streak(self):
        assert day_streak(pd.Series([100.0])) == 0


class TestGapPct:
    def test_gap_up(self):
        assert gap_pct(100.0, 103.0) == pytest.approx(0.03)

    def test_gap_down(self):
        assert gap_pct(100.0, 97.0) == pytest.approx(-0.03)

    def test_zero_prior_close_returns_none(self):
        assert gap_pct(0.0, 97.0) is None


class TestAverageDailyRange:
    def test_adr_is_mean_range_over_close(self):
        b = _bars([("d1", 100, 110, 100, 105, 1), ("d2", 105, 106, 100, 103, 1)])
        # ranges 10/105 and 6/103 -> mean of 0.0952 and 0.0583
        assert average_daily_range_pct(b, window=2) == pytest.approx(0.0768, abs=1e-3)

    def test_insufficient_history_returns_none(self):
        assert average_daily_range_pct(_bars([("d1", 1, 2, 1, 1.5, 1)]), window=5) is None


class TestPriorDayLevels:
    def test_returns_previous_bar_high_low_close(self):
        b = _bars([("d1", 100, 110, 99, 105, 1), ("d2", 105, 108, 103, 107, 1)])
        lv = prior_day_levels(b)
        assert lv == {"pdh": 110.0, "pdl": 99.0, "pdc": 105.0}

    def test_single_bar_returns_none(self):
        assert prior_day_levels(_bars([("d1", 1, 2, 1, 1.5, 1)])) is None


class TestFloorPivots:
    def test_pivot_is_hlc_average(self):
        p = floor_pivots(110.0, 100.0, 106.0)
        assert p["p"] == pytest.approx((110 + 100 + 106) / 3)

    def test_r1_above_and_s1_below_pivot(self):
        p = floor_pivots(110.0, 100.0, 106.0)
        assert p["s1"] < p["p"] < p["r1"]

    def test_r2_and_s2_are_wider_than_r1_s1(self):
        p = floor_pivots(110.0, 100.0, 106.0)
        assert p["r2"] > p["r1"] and p["s2"] < p["s1"]


class TestPullbackFromHigh:
    def test_at_the_high_is_zero(self):
        assert pullback_from_high(pd.Series([100.0, 105.0, 110.0]), 3) == pytest.approx(0.0)

    def test_below_the_high_is_negative(self):
        assert pullback_from_high(pd.Series([100.0, 110.0, 99.0]), 3) == pytest.approx(-0.10)

    def test_insufficient_history_returns_none(self):
        assert pullback_from_high(pd.Series([100.0]), 5) is None


class TestRangeContraction:
    def test_contraction_below_one_when_recent_range_is_tighter(self):
        highs = pd.Series([110.0] * 15 + [102.0] * 5)
        lows = pd.Series([100.0] * 15 + [101.0] * 5)
        assert range_contraction(highs, lows, short=5, long=20) < 1.0

    def test_no_contraction_is_about_one(self):
        highs, lows = pd.Series([110.0] * 20), pd.Series([100.0] * 20)
        assert range_contraction(highs, lows, short=5, long=20) == pytest.approx(1.0)

    def test_insufficient_history_returns_none(self):
        assert range_contraction(pd.Series([1.0]), pd.Series([1.0]), 5, 20) is None


class TestVolumeDryup:
    def test_below_one_when_recent_volume_is_light(self):
        v = pd.Series([1000.0] * 15 + [400.0] * 5)
        # long window includes the light days: (15*1000 + 5*400)/20 = 850; 400/850
        assert volume_dryup(v, short=5, long=20) == pytest.approx(400 / 850, abs=1e-3)

    def test_insufficient_history_returns_none(self):
        assert volume_dryup(pd.Series([1.0]), 5, 20) is None


class TestAtrDistance:
    def test_distance_expressed_in_atr_units(self):
        assert atr_distance(105.0, 100.0, atr=2.5) == pytest.approx(2.0)

    def test_sign_follows_direction(self):
        assert atr_distance(95.0, 100.0, atr=2.5) == pytest.approx(-2.0)

    def test_zero_atr_returns_none(self):
        assert atr_distance(105.0, 100.0, atr=0.0) is None


class TestGapStats:
    def test_measures_gap_frequency_and_continuation(self):
        # 4 bars: two gap up (>1%), of which one closes above its open
        b = _bars([
            ("d1", 100, 102, 99, 100, 1),
            ("d2", 103, 105, 102, 104, 1),   # gap +3%, closes above open -> continuation
            ("d3", 104, 105, 100, 101, 1),   # no gap
            ("d4", 104, 106, 102, 102, 1),   # gap +3%, closes below open -> fade
        ])
        st = gap_stats(b, threshold=0.01)
        assert st["gap_count"] == 2
        assert st["gap_rate"] == pytest.approx(2 / 3)
        assert st["continuation_rate"] == pytest.approx(0.5)

    def test_no_gaps_returns_zeroed_stats(self):
        b = _bars([("d1", 100, 101, 99, 100, 1), ("d2", 100, 101, 99, 100, 1)])
        st = gap_stats(b, threshold=0.01)
        assert st["gap_count"] == 0 and st["continuation_rate"] is None

    def test_single_bar_returns_none(self):
        assert gap_stats(_bars([("d1", 1, 2, 1, 1.5, 1)]), threshold=0.01) is None
