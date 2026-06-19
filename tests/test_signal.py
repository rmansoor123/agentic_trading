from barstore.strategy.signal import Signal, Direction


def test_direction_constants():
    assert Direction.BUY == "BUY"
    assert Direction.SELL == "SELL"
    assert Direction.HOLD == "HOLD"


def test_signal_holds_fields():
    s = Signal(ticker="AAA", direction=Direction.BUY, conviction=80,
               rules={"spread_pct": 8.0}, strategy="ma_crossover", as_of="2020-01-06")
    assert s.ticker == "AAA"
    assert s.direction == "BUY"
    assert s.conviction == 80
    assert s.rules["spread_pct"] == 8.0
    assert s.strategy == "ma_crossover"
    assert s.as_of == "2020-01-06"
