"""Intraday reference frame from 1-minute bars.

The volume curve is the piece that fixes the volume signal: the current one assumes
volume accrues LINEARLY through the session, so it flags every normal open as a surge.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.intraday.profile import (SESSION_MINUTES, volume_curve,
                                       expected_volume_fraction, relative_volume,
                                       intraday_atr, opening_range_stats,
                                       session_profile)


def _minutes(day: str, shape=None, price=100.0, drift=0.0):
    """One session of 1-minute bars. `shape` weights volume per minute."""
    rows = []
    px = price
    for i in range(SESSION_MINUTES):
        mins = 13 * 60 + 30 + i
        px *= 1 + drift
        v = 1000.0 if shape is None else float(shape[i])
        rows.append({"datetime": f"{day} {mins // 60:02d}:{mins % 60:02d}:00",
                     "open": px, "high": px * 1.002, "low": px * 0.998,
                     "close": px, "volume": v})
    return rows


def _u_shape():
    """Realistic intraday volume: heavy open, thin midday, heavy close."""
    x = np.linspace(0, 1, SESSION_MINUTES)
    return 3000 * np.exp(-8 * x) + 2000 * np.exp(-8 * (1 - x)) + 300


def _bars(days=40, shape=None, drift=0.0):
    rows = []
    for d in range(days):
        rows += _minutes(f"2026-06-{1 + d % 28:02d}" if d < 28 else f"2026-07-{d - 27:02d}",
                         shape=shape, drift=drift)
    return pd.DataFrame(rows)


class TestVolumeCurve:
    def test_is_cumulative_and_ends_at_one(self):
        c = volume_curve(_bars())
        assert c[-1] == pytest.approx(1.0)
        assert all(a <= b + 1e-9 for a, b in zip(c, c[1:]))

    def test_flat_volume_gives_a_linear_curve(self):
        c = volume_curve(_bars(shape=None), buckets=26)
        assert c[12] == pytest.approx(13 / 26, abs=0.02)

    def test_u_shaped_volume_front_loads_the_curve(self):
        """The whole reason the linear assumption is wrong."""
        c = volume_curve(_bars(shape=_u_shape()), buckets=26)
        linear = 7 / 26                     # first ~1h05 of a 6.5h session
        assert c[6] > linear * 1.5, f"first hour should exceed linear, got {c[6]:.3f}"

    def test_insufficient_days_returns_none(self):
        assert volume_curve(_bars(days=5), min_days=20) is None

    def test_one_huge_day_does_not_dominate_the_shape(self):
        """Each day is normalised to its own total before averaging."""
        normal = _bars(days=30, shape=_u_shape())
        huge = pd.DataFrame(_minutes("2026-09-01", shape=_u_shape() * 10_000))
        assert volume_curve(normal, buckets=26) == pytest.approx(
            volume_curve(pd.concat([normal, huge]), buckets=26), abs=0.02)

    def test_ignores_bars_outside_the_regular_session(self):
        pre = pd.DataFrame([{"datetime": "2026-06-01 08:00:00", "open": 1, "high": 1,
                             "low": 1, "close": 1, "volume": 1e9}])
        with_pre = pd.concat([_bars(), pre])
        assert volume_curve(with_pre) == pytest.approx(volume_curve(_bars()), abs=1e-9)

    def test_empty_input_returns_none(self):
        assert volume_curve(pd.DataFrame()) is None


class TestExpectedFraction:
    def _curve(self):
        return volume_curve(_bars(shape=_u_shape()), buckets=26)

    def test_zero_before_the_open(self):
        assert expected_volume_fraction(self._curve(), -5) == 0.0

    def test_one_after_the_close(self):
        assert expected_volume_fraction(self._curve(), SESSION_MINUTES + 10) == 1.0

    def test_rises_monotonically_through_the_session(self):
        c = self._curve()
        vals = [expected_volume_fraction(c, m) for m in range(0, SESSION_MINUTES, 15)]
        assert all(a <= b + 1e-9 for a, b in zip(vals, vals[1:]))

    def test_empty_curve_is_safe(self):
        assert expected_volume_fraction([], 100) == 0.0


class TestRelativeVolume:
    def _curve(self):
        return volume_curve(_bars(shape=_u_shape()), buckets=26)

    def test_normal_pace_is_about_one(self):
        c = self._curve()
        adv = 1_000_000.0
        mins = 60
        expected = adv * expected_volume_fraction(c, mins)
        assert relative_volume(expected, c, mins, adv) == pytest.approx(1.0, abs=0.01)

    def test_double_pace_is_about_two(self):
        c = self._curve()
        adv, mins = 1_000_000.0, 60
        expected = adv * expected_volume_fraction(c, mins)
        assert relative_volume(2 * expected, c, mins, adv) == pytest.approx(2.0, abs=0.02)

    def test_a_normal_open_is_not_flagged_as_a_surge(self):
        """The linear model calls a normal open a 2x surge. The curve must not."""
        c = self._curve()
        adv, mins = 1_000_000.0, 30
        actual = adv * expected_volume_fraction(c, mins)      # exactly normal
        linear_expectation = adv * (mins / SESSION_MINUTES)
        assert actual / linear_expectation > 1.5, "fixture must reproduce the problem"
        assert relative_volume(actual, c, mins, adv) == pytest.approx(1.0, abs=0.02)

    def test_no_curve_or_no_adv_returns_none(self):
        assert relative_volume(1e6, [], 60, 1e6) is None
        assert relative_volume(1e6, self._curve(), 60, 0) is None


class TestIntradayAtr:
    def test_is_a_fraction_of_price(self):
        a = intraday_atr(_bars(drift=0.0002))
        assert a is not None and 0 < a < 0.05

    def test_insufficient_days_returns_none(self):
        assert intraday_atr(_bars(days=3), min_days=20) is None

    def test_is_much_smaller_than_a_daily_atr(self):
        """A 5-minute ATR used as a daily stop, or vice versa, is a sizing error."""
        assert intraday_atr(_bars(drift=0.0002), minutes=5) < 0.02


class TestOpeningRangeStats:
    def test_reports_breakout_and_hold_rates(self):
        st = opening_range_stats(_bars(drift=0.0003))
        assert st["days"] > 0
        assert 0.0 <= st["breakout_rate"] <= 1.0

    def test_a_trending_session_breaks_out_and_holds(self):
        st = opening_range_stats(_bars(drift=0.0008))
        assert st["breakout_rate"] > 0.5 and st["hold_rate"] > 0.5

    def test_reports_average_range_width(self):
        st = opening_range_stats(_bars(drift=0.0003))
        assert st["avg_or_width_pct"] is not None and st["avg_or_width_pct"] > 0

    def test_insufficient_days_returns_none(self):
        assert opening_range_stats(_bars(days=3), min_days=20) is None


class TestSessionProfile:
    def test_bundles_everything_the_intraday_layer_needs(self):
        p = session_profile(_bars(shape=_u_shape(), drift=0.0003))
        assert set(p) == {"volume_curve", "intraday_atr_pct", "opening_range"}
        assert p["volume_curve"][-1] == pytest.approx(1.0)

    def test_returns_none_without_enough_history(self):
        assert session_profile(_bars(days=3)) is None


def test_session_follows_eastern_time_in_winter():
    # January is EST: the session is 14:30-21:00 UTC. Front-load volume in the first 15
    # minutes after 14:30 UTC; a fixed 13:30 UTC window would put it in the second hour.
    rows = []
    for d in range(1, 26):
        for i in range(SESSION_MINUTES):
            mins = 14 * 60 + 30 + i
            rows.append({"datetime": f"2026-01-{d:02d} {mins // 60:02d}:{mins % 60:02d}:00",
                         "open": 100.0, "high": 100.2, "low": 99.8, "close": 100.0,
                         "volume": 10000.0 if i < 15 else 100.0})
    curve = volume_curve(pd.DataFrame(rows), buckets=26, min_days=20)
    assert curve is not None
    assert curve[0] > 0.5            # first 15 ET minutes carry most of the day
