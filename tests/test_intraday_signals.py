from barstore.intraday.state import IntradayState
from barstore.intraday.feed import Tick
from barstore.intraday.signals import (LevelCross, OpeningRangeBreakout, VWAPMomentum,
                                        VolumeSurge, SignalContext, SignalEngine)


def _feed(state, seq):   # seq: list of (ts, price, vol)
    for ts, p, v in seq:
        state.update(Tick(state.ticker, ts, float(p), float(v)))


def test_opening_range_breakout_fires_once_long():
    s = IntradayState("AAA", opening_range_minutes=1)
    ctx = SignalContext()
    sig = OpeningRangeBreakout()
    _feed(s, [(0, 10, 100), (30, 12, 100), (60, 11, 100)])   # OR high 12 (0..60s)
    assert sig.check(s, ctx) is None                          # not broken yet
    _feed(s, [(90, 12.5, 100)])
    lead = sig.check(s, ctx)
    assert lead and lead.signal == "orb" and lead.direction == "long"
    _feed(s, [(120, 13, 100)])
    assert sig.check(s, ctx) is None                          # dedup: once per side


def test_level_cross_target_then_stop():
    s = IntradayState("AAA")
    ctx = SignalContext(entry=10.0, stop=9.0, target=12.0)
    sig = LevelCross()
    _feed(s, [(0, 11, 100)])
    assert sig.check(s, ctx) is None
    _feed(s, [(1, 12.1, 100)])
    assert "target" in sig.check(s, ctx).detail.lower()
    _feed(s, [(2, 8.9, 100)])
    assert "stop" in sig.check(s, ctx).detail.lower()


def test_vwap_reclaim_fires():
    s = IntradayState("AAA")
    ctx = SignalContext(params={"momentum_pct": 0.03})
    sig = VWAPMomentum()
    _feed(s, [(0, 10, 100), (1, 9, 100)])   # below vwap
    sig.check(s, ctx)
    _feed(s, [(2, 11, 100)])                 # reclaim vwap
    lead = sig.check(s, ctx)
    assert lead and "vwap" in lead.detail.lower()


def test_volume_surge_fires_over_pace():
    s = IntradayState("AAA")
    ctx = SignalContext(avg_daily_volume=1000.0, params={"volume_surge_mult": 2.0})
    sig = VolumeSurge()
    _feed(s, [(0, 10, 3000)])                # 3000 >> 2x early pace
    assert sig.check(s, ctx) is not None


def test_signal_engine_runs_all():
    s = IntradayState("AAA", opening_range_minutes=1)
    ctx = SignalContext(avg_daily_volume=1000.0, params={})
    engine = SignalEngine([OpeningRangeBreakout(), VolumeSurge()])
    _feed(s, [(0, 10, 5000), (30, 12, 100), (60, 11, 100), (90, 12.5, 100)])
    leads = engine.on_tick(s, ctx)
    assert {l.signal for l in leads}                     # at least one fired
