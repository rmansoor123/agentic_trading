"""Signal-quality guards: VWAP hysteresis + disarming open-anchored signals on a late start.

Both address defects observed in a live session on 2026-08-24: 255 `vwap` leads where
16 of 44 ticker+signal pairs fired long AND short (price chopping across VWAP), and
`orb` firing both directions within the same second because the "opening range" was
built from the mid-session connect rather than the 09:30 open.
"""
from barstore.intraday.signals import (SignalContext, OpeningRangeBreakout,
                                       VWAPMomentum, VolumeSurge)
from barstore.intraday.state import IntradayState
from barstore.intraday.feed import Tick


def _state_at(prices, vwap_prices=None, ticker="TEST", t0=1000.0):
    """Drive an IntradayState through `prices` (one tick per second, volume 100)."""
    st = IntradayState(ticker)
    for i, p in enumerate(prices):
        st.update(Tick(ticker, t0 + i, p, 100.0))
    return st


class TestVWAPHysteresis:
    def _ctx(self, band=0.002, max_cross=4):
        return SignalContext(params={"vwap_band_pct": band, "vwap_max_crossings": max_cross})

    def test_a_cross_beyond_the_band_fires(self):
        sig, ctx = VWAPMomentum(), self._ctx()
        st = _state_at([100.0, 100.0])           # establishes VWAP ~100, side below/at
        sig.check(st, ctx)
        st.update(Tick("TEST", 1010.0, 105.0, 100.0))   # well above VWAP
        lead = sig.check(st, ctx)
        assert lead is not None and lead.direction == "long"

    def test_noise_inside_the_band_does_not_fire(self):
        sig, ctx = VWAPMomentum(), self._ctx(band=0.01)   # 1% band
        st = _state_at([100.0] * 5)
        sig.check(st, ctx)
        fired = []
        # oscillate by a few basis points around VWAP — pure chop, well inside the band
        for i, p in enumerate([100.02, 99.98, 100.03, 99.97, 100.01, 99.99]):
            st.update(Tick("TEST", 1100.0 + i, p, 100.0))
            lead = sig.check(st, ctx)
            if lead is not None:
                fired.append(lead)
        assert fired == [], f"chop inside the band produced {len(fired)} leads"

    def test_crossings_are_capped_per_session(self):
        sig, ctx = VWAPMomentum(), self._ctx(band=0.0, max_cross=2)
        st = _state_at([100.0] * 3)
        sig.check(st, ctx)
        fired = []
        for i in range(20):                       # 20 alternating crosses
            st.update(Tick("TEST", 1200.0 + i, 130.0 if i % 2 == 0 else 70.0, 100.0))
            lead = sig.check(st, ctx)
            if lead is not None and "VWAP" in lead.detail:
                fired.append(lead)
        assert len(fired) <= 2, f"cap not enforced: {len(fired)} crossing leads"


class TestLateStartDisarm:
    def test_orb_does_not_fire_when_not_anchored_to_the_open(self):
        sig = OpeningRangeBreakout()
        ctx = SignalContext(anchored_to_open=False, params={})
        st = _state_at([10.0, 10.5, 9.5, 11.0, 12.0, 13.0])
        st.or_ready, st.or_high, st.or_low = True, 10.5, 9.5
        assert sig.check(st, ctx) is None

    def test_orb_fires_normally_when_anchored(self):
        sig = OpeningRangeBreakout()
        ctx = SignalContext(anchored_to_open=True, params={})
        st = _state_at([10.0, 10.5, 9.5])
        st.or_ready, st.or_high, st.or_low = True, 10.5, 9.5
        st.update(Tick("TEST", 1000.0 + 31 * 60, 12.0, 100.0))   # past the 30-min range
        lead = sig.check(st, ctx)
        assert lead is not None and lead.signal == "orb" and lead.direction == "long"

    def test_volume_surge_does_not_fire_when_not_anchored(self):
        sig = VolumeSurge()
        ctx = SignalContext(anchored_to_open=False, avg_daily_volume=1_000_000, params={})
        st = _state_at([10.0] * 5)
        assert sig.check(st, ctx) is None

    def test_anchored_defaults_to_true_so_existing_behaviour_is_unchanged(self):
        assert SignalContext().anchored_to_open is True
