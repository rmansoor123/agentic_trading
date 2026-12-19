"""Per-ticker intraday state accumulated from ticks: VWAP, opening range, day volume,
and net buying (tick-rule signed volume, barstore.flow.netbuy)."""
from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

from barstore.flow.netbuy import NetBuying

from .feed import Tick

_ET = ZoneInfo("America/New_York")


def session_minute(ts: float) -> int:
    """Minutes since 09:30 ET on the tick's own date (bar 0 = 09:30)."""
    t = _dt.datetime.fromtimestamp(ts, _ET)
    return t.hour * 60 + t.minute - 570


class IntradayState:
    def __init__(self, ticker: str, opening_range_minutes: int = 30):
        self.ticker = ticker
        self.opening_range_minutes = opening_range_minutes
        self._pv = 0.0
        self._v = 0.0
        self.day_volume = 0.0
        self.last_price: float | None = None
        self.last_ts: float | None = None
        self.session_open: float | None = None
        self.session_open_ts: float | None = None
        self.or_high: float | None = None
        self.or_low: float | None = None
        self.or_ready = False
        self.net_buying = NetBuying()

    def update(self, tick: Tick) -> None:
        # Pre- and post-market prints are real trades but they are not the session.
        # Letting them through sets session_open to the first pre-market tick and
        # measures the opening range across it — thin, wide, and unrepresentative.
        if not tick.is_regular_session:
            return
        if self.session_open is None:
            self.session_open = tick.price
            self.session_open_ts = tick.ts
        self.last_price = tick.price
        self.last_ts = tick.ts
        self.day_volume += tick.volume
        self._pv += tick.price * tick.volume
        self._v += tick.volume
        self.net_buying.update(tick.price, tick.volume, session_minute(tick.ts))
        within_or = (tick.ts - self.session_open_ts) <= self.opening_range_minutes * 60
        if within_or:
            self.or_high = tick.price if self.or_high is None else max(self.or_high, tick.price)
            self.or_low = tick.price if self.or_low is None else min(self.or_low, tick.price)
        elif self.or_high is not None:
            self.or_ready = True

    @property
    def vwap(self) -> float | None:
        return self._pv / self._v if self._v else None

    @property
    def intraday_return(self) -> float:
        if self.session_open and self.last_price is not None:
            return self.last_price / self.session_open - 1.0
        return 0.0
