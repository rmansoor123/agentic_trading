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
