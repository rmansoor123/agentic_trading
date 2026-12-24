import datetime as dt

import pytest

from barstore.market_calendar import holidays, is_trading_day, session_close

D = dt.date.fromisoformat


@pytest.mark.parametrize("day", [
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25", "2027-03-26", "2027-07-05",
    "2027-06-18", "2027-12-24", "2023-01-02", "2025-04-18"])
def test_published_holidays(day):
    assert not is_trading_day(D(day)) and session_close(D(day)) is None


@pytest.mark.parametrize("day,hour", [
    ("2026-12-24", 13), ("2026-11-27", 13), ("2025-07-03", 13), ("2026-12-23", 16),
    ("2026-12-28", 16), ("2021-12-31", 16), ("2021-06-18", 16), ("2026-07-02", 16)])
def test_closing_time(day, hour):
    assert session_close(D(day)).hour == hour


def test_a_full_year_has_ten_weekday_holidays():
    assert len(holidays(2026)) == 10 and all(d.weekday() < 5 for d in holidays(2026))
