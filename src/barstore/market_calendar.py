"""NYSE trading days and closing times, by rule (no lookup, no network).

Covers the regular holidays and the 1 PM early closes. Unscheduled closures (a national day
of mourning, a storm) are not known here.
"""
from __future__ import annotations

import datetime as dt
from functools import lru_cache
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
REGULAR_CLOSE, EARLY_CLOSE = dt.time(16, 0), dt.time(13, 0)


def _nth(year: int, month: int, weekday: int, n: int) -> dt.date:
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _good_friday(y: int) -> dt.date:
    a, b, c = y % 19, y // 100, y % 100                     # Gregorian Easter (Meeus)
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month, day = divmod(h + el - 7 * m + 114, 31)
    return dt.date(y, month, day + 1) - dt.timedelta(days=2)


@lru_cache(maxsize=None)
def holidays(year: int) -> frozenset[dt.date]:
    memorial = dt.date(year, 5, 31)
    memorial -= dt.timedelta(days=memorial.weekday())
    out = {_nth(year, 1, 0, 3), _nth(year, 2, 0, 3), _good_friday(year), memorial,
           _nth(year, 9, 0, 1), _nth(year, 11, 3, 4)}
    fixed = [(7, 4), (12, 25)] + ([(6, 19)] if year >= 2022 else [])
    for month, day in fixed:                                # Sat -> Friday, Sun -> Monday
        d = dt.date(year, month, day)
        out.add(d + dt.timedelta(days={5: -1, 6: 1}.get(d.weekday(), 0)))
    ny = dt.date(year, 1, 1)                                # a Saturday Jan 1 is not observed
    out.add(ny + dt.timedelta(days=1) if ny.weekday() == 6 else ny)
    return frozenset(out)


def is_trading_day(d: dt.date) -> bool:
    return d.weekday() < 5 and d not in holidays(d.year)


def session_close(d: dt.date) -> dt.datetime | None:
    """Closing time in ET, or None when the exchange is closed that day."""
    if not is_trading_day(d):
        return None
    early = (d == _nth(d.year, 11, 3, 4) + dt.timedelta(days=1)
             or (d.month, d.day) in ((7, 3), (12, 24)))
    return dt.datetime.combine(d, EARLY_CLOSE if early else REGULAR_CLOSE, tzinfo=ET)
