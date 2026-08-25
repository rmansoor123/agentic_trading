"""Market-session helpers: is the market open, when does it open/close, is this a late start."""
import datetime as dt

from barstore.intraday.session import (ET, MarketState, market_state, session_bounds,
                                       is_late_start)


def _et(y, m, d, hh, mm):
    return dt.datetime(y, m, d, hh, mm, tzinfo=ET)


class TestSessionBounds:
    def test_regular_session_is_0930_to_1600_et(self):
        open_ts, close_ts = session_bounds(_et(2026, 8, 24, 12, 0))
        assert open_ts == _et(2026, 8, 24, 9, 30)
        assert close_ts == _et(2026, 8, 24, 16, 0)

    def test_bounds_are_for_the_calendar_day_of_the_given_moment(self):
        open_ts, _ = session_bounds(_et(2026, 8, 24, 6, 0))
        assert open_ts.date() == dt.date(2026, 8, 24)


class TestMarketState:
    def test_open_during_regular_hours_on_a_weekday(self):
        assert market_state(_et(2026, 8, 24, 10, 0)) is MarketState.OPEN

    def test_open_at_exactly_0930(self):
        assert market_state(_et(2026, 8, 24, 9, 30)) is MarketState.OPEN

    def test_closed_at_exactly_1600(self):
        assert market_state(_et(2026, 8, 24, 16, 0)) is MarketState.CLOSED

    def test_premarket_is_before_open(self):
        assert market_state(_et(2026, 8, 24, 7, 0)) is MarketState.BEFORE_OPEN

    def test_after_hours_is_closed(self):
        assert market_state(_et(2026, 8, 24, 17, 25)) is MarketState.CLOSED

    def test_weekend_is_closed(self):
        assert market_state(_et(2026, 8, 22, 12, 0)) is MarketState.CLOSED   # Saturday
        assert market_state(_et(2026, 8, 23, 12, 0)) is MarketState.CLOSED   # Sunday


class TestLateStart:
    def test_connecting_before_the_opening_range_closes_is_not_late(self):
        # opening range = 30 min, so connecting at 09:45 still captures part of it
        assert is_late_start(_et(2026, 8, 24, 9, 45), opening_range_minutes=30) is False

    def test_connecting_at_the_open_is_not_late(self):
        assert is_late_start(_et(2026, 8, 24, 9, 30), opening_range_minutes=30) is False

    def test_connecting_after_the_opening_range_is_late(self):
        assert is_late_start(_et(2026, 8, 24, 10, 1), opening_range_minutes=30) is True

    def test_mid_session_connect_is_late(self):
        assert is_late_start(_et(2026, 8, 24, 15, 30), opening_range_minutes=30) is True
