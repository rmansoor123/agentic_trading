from barstore.risk.stops import stop_level


def test_long_stop_below_entry():
    assert stop_level(100.0, 0.05) == 95.0


def test_short_stop_above_entry():
    assert stop_level(100.0, 0.05, direction="SELL") == 105.0
