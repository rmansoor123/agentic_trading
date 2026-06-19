import pandas as pd
from barstore.strategy.baselines.ma_crossover import MACrossover


def _hist(closes):
    return pd.DataFrame({"date": [f"2020-01-{i+1:02d}" for i in range(len(closes))],
                         "close": closes})


def test_buy_when_fast_above_slow_with_known_conviction():
    # closes 10..14; fast(2)=mean(13,14)=13.5; slow(4)=mean(11,12,13,14)=12.5
    # spread_pct = (13.5-12.5)/12.5*100 = 8.0; conviction = round(8.0*10)=80
    s = MACrossover(fast=2, slow=4, k=10.0)
    sig = s.signal_for("AAA", _hist([10, 11, 12, 13, 14]), "2020-01-05")
    assert sig.direction == "BUY"
    assert sig.conviction == 80
    assert sig.rules["fast_ma"] == 13.5
    assert sig.rules["slow_ma"] == 12.5


def test_sell_when_fast_below_slow():
    s = MACrossover(fast=2, slow=4, k=10.0)
    sig = s.signal_for("AAA", _hist([14, 13, 12, 11, 10]), "2020-01-05")
    assert sig.direction == "SELL"


def test_insufficient_history_returns_none():
    s = MACrossover(fast=2, slow=4)
    assert s.signal_for("AAA", _hist([10, 11, 12]), "2020-01-03") is None
