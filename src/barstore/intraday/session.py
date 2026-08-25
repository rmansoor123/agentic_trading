"""US equity regular-session helpers — pure, no IO.

The live feed only carries data during the regular session, so the UI must be able to
say plainly whether the market is open rather than showing an ambiguous empty panel.

Regular hours only (09:30–16:00 ET). Exchange holidays are NOT modelled here: the
authoritative signal is the feed's own market-status field, which the service prefers
when a socket is connected. This module answers the question before any socket exists.
"""
from __future__ import annotations

import datetime as dt
from enum import Enum
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

_OPEN = dt.time(9, 30)
_CLOSE = dt.time(16, 0)


class MarketState(str, Enum):
    OPEN = "open"
    BEFORE_OPEN = "before_open"
    CLOSED = "closed"


def session_bounds(now: dt.datetime) -> tuple[dt.datetime, dt.datetime]:
    """Regular-session open/close datetimes for the calendar day of `now` (ET)."""
    d = now.astimezone(ET)
    return (dt.datetime.combine(d.date(), _OPEN, tzinfo=ET),
            dt.datetime.combine(d.date(), _CLOSE, tzinfo=ET))


def market_state(now: dt.datetime) -> MarketState:
    """OPEN inside regular hours on a weekday; BEFORE_OPEN earlier the same weekday."""
    d = now.astimezone(ET)
    if d.weekday() >= 5:                       # Saturday / Sunday
        return MarketState.CLOSED
    open_ts, close_ts = session_bounds(d)
    if d < open_ts:
        return MarketState.BEFORE_OPEN
    if d >= close_ts:
        return MarketState.CLOSED
    return MarketState.OPEN


def is_late_start(now: dt.datetime, opening_range_minutes: int = 30) -> bool:
    """True when connecting now would miss the whole opening range.

    Signals anchored to the open (opening-range breakout, session volume pace) cannot be
    computed from a mid-session connect — the state would be built from whenever the
    socket happened to attach, producing a few-cent 'opening range' and a day volume
    counting only ticks since connection. Those signals stay disarmed instead.
    """
    open_ts, _ = session_bounds(now)
    return now.astimezone(ET) > open_ts + dt.timedelta(minutes=opening_range_minutes)


def next_open(now: dt.datetime) -> dt.datetime:
    """The next regular-session open at or after `now` (skips weekends)."""
    d = now.astimezone(ET)
    open_ts, _ = session_bounds(d)
    if d < open_ts and d.weekday() < 5:
        return open_ts
    nxt = d.date() + dt.timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += dt.timedelta(days=1)
    return dt.datetime.combine(nxt, _OPEN, tzinfo=ET)
