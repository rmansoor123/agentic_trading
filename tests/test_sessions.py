"""Trading-session detection.

A market holiday still receives rows from the vendor — 47 on Labor Day 2026-09-07,
against roughly twelve thousand on a normal day. Those rows moved bars["date"].max()
onto a closed market, and that maximum is where every `as_of` in the system came from,
so leads and research reports were stamped with a date that never traded while carrying
the prior session's prices.
"""
import pandas as pd
import pytest

from barstore import sessions as S


def _bars(spec):
    """spec: {date: n_tickers} -> a bar frame with that breadth per date."""
    rows = []
    for date, n in spec.items():
        for i in range(n):
            rows.append({"ticker": f"T{i:05d}", "date": date, "close": 10.0,
                         "open": 10.0, "high": 10.1, "low": 9.9, "volume": 1e6})
    return pd.DataFrame(rows)


def _normal_run(n_days, breadth=200, start=0):
    dates = pd.bdate_range("2026-01-05", periods=start + n_days).strftime("%Y-%m-%d")
    return {d: breadth for d in dates[start:]}


class TestHolidayDetection:
    def test_a_thin_day_among_full_days_is_not_a_session(self):
        spec = _normal_run(40)
        holiday = list(spec)[20]
        spec[holiday] = 3                       # the vendor's handful of junk prints
        bars = _bars(spec)
        assert not S.is_session(bars, holiday)
        assert holiday in S.non_sessions(bars).index

    def test_full_days_around_it_remain_sessions(self):
        spec = _normal_run(40)
        dates = list(spec)
        spec[dates[20]] = 3
        bars = _bars(spec)
        for d in (dates[19], dates[21], dates[0], dates[-1]):
            assert S.is_session(bars, d), f"{d} should be a session"

    def test_last_session_skips_a_trailing_holiday(self):
        """The exact 2026-09-07 defect: the newest date is the closed one."""
        spec = _normal_run(40)
        dates = list(spec)
        spec[dates[-1]] = 3
        bars = _bars(spec)
        assert bars["date"].max() == dates[-1]          # the naive answer
        assert S.last_session(bars) == dates[-2]        # the correct one

    def test_drop_non_sessions_removes_only_the_holiday_rows(self):
        spec = _normal_run(40)
        dates = list(spec)
        spec[dates[20]] = 3
        bars = _bars(spec)
        out = S.drop_non_sessions(bars)
        assert len(out) == len(bars) - 3
        assert dates[20] not in set(out["date"])


class TestLocalReference:
    def test_a_growing_universe_does_not_mark_its_own_past_as_closed(self):
        """The reference must be LOCAL.

        This store starts in 1962 with a few hundred tickers against twelve thousand
        today. A first version compared every date to the present-day universe and
        flagged 12,403 non-sessions — essentially all of history.
        """
        spec = {}
        spec.update(_normal_run(30, breadth=20))                    # early, thin era
        later = pd.bdate_range("2026-06-01", periods=30).strftime("%Y-%m-%d")
        spec.update({d: 2000 for d in later})                       # modern era
        bars = _bars(spec)
        early = list(spec)[5]
        assert S.is_session(bars, early), "an early low-breadth era is still trading"
        assert len(S.non_sessions(bars)) == 0

    def test_a_holiday_is_caught_in_both_eras(self):
        spec = {}
        early = _normal_run(30, breadth=20)
        spec.update(early)
        e_dates = list(early)
        spec[e_dates[15]] = 1
        bars = _bars(spec)
        assert not S.is_session(bars, e_dates[15])


class TestDegenerateInputs:
    def test_empty_store(self):
        empty = pd.DataFrame({"ticker": [], "date": []})
        assert S.last_session(empty) is None
        assert len(S.session_coverage(empty)) == 0
        assert len(S.drop_non_sessions(empty)) == 0

    def test_a_store_shorter_than_the_reference_window(self):
        bars = _bars({"2026-01-05": 100, "2026-01-06": 100, "2026-01-07": 2})
        assert S.last_session(bars) == "2026-01-06"

    def test_a_single_date_is_a_session(self):
        bars = _bars({"2026-01-05": 100})
        assert S.last_session(bars) == "2026-01-05"

    def test_unknown_date_is_not_a_session(self):
        assert not S.is_session(_bars(_normal_run(30)), "1999-01-01")
