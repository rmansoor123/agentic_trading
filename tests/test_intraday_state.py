from barstore.intraday.state import IntradayState
from barstore.intraday.feed import Tick


def test_state_vwap_and_return_and_opening_range():
    s = IntradayState("AAA", opening_range_minutes=1)   # 60s opening range
    base = 1000.0
    for i, (p, v) in enumerate([(10, 100), (12, 100), (9, 100), (11, 100)]):
        s.update(Tick("AAA", base + i * 30, float(p), float(v)))   # ts 0,30,60,90s
    assert s.last_price == 11.0
    assert s.day_volume == 400.0
    assert abs(s.vwap - (10 * 100 + 12 * 100 + 9 * 100 + 11 * 100) / 400) < 1e-9
    assert abs(s.intraday_return - (11 / 10 - 1)) < 1e-9
    assert s.or_ready and s.or_high == 12.0 and s.or_low == 9.0   # OR = ticks in first 60s


def test_state_tracks_net_buying_by_session_minute():
    import datetime as dt
    from zoneinfo import ZoneInfo
    open_ts = dt.datetime(2026, 12, 18, 9, 30, tzinfo=ZoneInfo("America/New_York")).timestamp()
    s = IntradayState("AAA")
    for i, (p, v) in enumerate([(10.0, 100), (10.1, 200), (10.0, 50), (10.0, 25)]):
        s.update(Tick("AAA", open_ts + i * 60, p, float(v)))
    nb = s.net_buying
    assert nb.buy == 200 and nb.sell == 75 and nb.ratio == 125 / 275
    assert nb.points() == [[0, 0.0], [1, 200.0], [2, 150.0], [3, 125.0]]
    # pre-market prints never reach the session's net buying
    s.update(Tick("AAA", open_ts - 3600, 99.0, 1e6, "extended-hours"))
    assert s.net_buying.buy == 200
