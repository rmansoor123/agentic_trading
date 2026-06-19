import pandas as pd
from barstore.strategy.baselines.mean_reversion import MeanReversion


def _hist(closes):
    return pd.DataFrame({"date": [f"2020-01-{i+1:02d}" for i in range(len(closes))],
                         "close": closes})


def test_buy_when_two_sigma_below_mean():
    # window [10,10,10,10,5]: mean=9, std(ddof=0)=2, latest=5 -> z=-2.0
    s = MeanReversion(lookback=5, entry_z=2.0, k=25.0)
    sig = s.signal_for("AAA", _hist([10, 10, 10, 10, 5]), "2020-01-05")
    assert sig.direction == "BUY"
    assert sig.rules["z"] == -2.0
    assert sig.conviction == 50           # |z| * k = 2 * 25


def test_sell_when_two_sigma_above_mean():
    # window [10,10,10,10,15]: mean=11, std=2, latest=15 -> z=2.0
    s = MeanReversion(lookback=5, entry_z=2.0, k=25.0)
    sig = s.signal_for("AAA", _hist([10, 10, 10, 10, 15]), "2020-01-05")
    assert sig.direction == "SELL"


def test_hold_inside_band():
    # window [9,11,9,11,10]: mean=10, latest=10 -> z=0.0, well inside the band
    s = MeanReversion(lookback=5, entry_z=2.0)
    sig = s.signal_for("AAA", _hist([9, 11, 9, 11, 10]), "2020-01-05")
    assert sig.direction == "HOLD"
    assert sig.conviction == 0
