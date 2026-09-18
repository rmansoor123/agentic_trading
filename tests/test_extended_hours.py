"""Pre- and post-market prints must not be treated as the regular session.

The EODHD socket was documented as carrying regular-session data only. It does not:
connecting at 19:40 local on 2026-09-17 returned live extended-hours prints for AAPL,
MSFT, NVDA, AMZN and SPY. IntradayState takes its session open from the FIRST tick it
sees, so connecting before the bell would have set the open to a pre-market print and
measured the 30-minute opening range across thin pre-market trade — making every
opening-range breakout signal wrong on the first live test.
"""
import json

from barstore.intraday.feed import LiveFeed, Tick
from barstore.intraday.state import IntradayState


class TestParsingCarriesMarketState:
    def test_extended_hours_frame_is_flagged(self):
        raw = json.dumps({"s": "AAPL", "p": 336.15, "v": 5, "t": 1789689384897,
                          "ms": "extended-hours"})
        t = LiveFeed.parse_message(raw)
        assert t is not None
        assert t.market_state == "extended-hours"
        assert not t.is_regular_session

    def test_regular_frame_is_flagged(self):
        raw = json.dumps({"s": "AAPL", "p": 336.15, "v": 5, "t": 1789689384897,
                          "ms": "regular"})
        assert LiveFeed.parse_message(raw).is_regular_session

    def test_a_frame_without_ms_defaults_to_regular(self):
        """Replay ticks built from daily bars carry no ms and must still work."""
        raw = json.dumps({"s": "AAPL", "p": 336.15, "v": 5, "t": 1789689384897})
        assert LiveFeed.parse_message(raw).is_regular_session

    def test_status_frames_are_still_ignored(self):
        assert LiveFeed.parse_message('{"status_code":200,"message":"Authorized"}') is None


class TestStateIgnoresExtendedHours:
    def _t(self, px, ts, state="regular", vol=100.0):
        return Tick("AAPL", ts, px, vol, state)

    def test_premarket_does_not_set_the_session_open(self):
        s = IntradayState("AAPL", opening_range_minutes=30)
        s.update(self._t(300.0, 1000.0, "extended-hours"))
        assert s.session_open is None, "a pre-market print opened the session"
        s.update(self._t(310.0, 5000.0, "regular"))
        assert s.session_open == 310.0

    def test_premarket_does_not_pollute_the_opening_range(self):
        s = IntradayState("AAPL", opening_range_minutes=30)
        # A wide, thin pre-market range that must be excluded entirely
        s.update(self._t(280.0, 1000.0, "extended-hours"))
        s.update(self._t(340.0, 1100.0, "extended-hours"))
        # The real session opens tight
        for i, px in enumerate((310.0, 312.0, 309.0)):
            s.update(self._t(px, 5000.0 + i * 60, "regular"))
        assert s.or_low == 309.0 and s.or_high == 312.0, \
            f"opening range {s.or_low}-{s.or_high} was polluted by pre-market"

    def test_premarket_volume_is_excluded(self):
        s = IntradayState("AAPL")
        s.update(self._t(300.0, 1000.0, "extended-hours", vol=9_999_999))
        assert s.day_volume == 0.0
        s.update(self._t(310.0, 5000.0, "regular", vol=100.0))
        assert s.day_volume == 100.0

    def test_premarket_does_not_move_vwap(self):
        s = IntradayState("AAPL")
        s.update(self._t(999.0, 1000.0, "extended-hours", vol=1000.0))
        assert s.vwap is None
        s.update(self._t(310.0, 5000.0, "regular", vol=100.0))
        assert s.vwap == 310.0
