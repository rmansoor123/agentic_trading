import pandas as pd
from barstore.strategy.baselines.momentum import Momentum


def _hist(start, end):
    return pd.DataFrame({"date": ["2020-01-01", "2020-01-02"], "close": [start, end]})


def test_ranks_top_buy_bottom_sell():
    # lookback=1 -> return = end/start - 1
    histories = {
        "A": _hist(10, 11),   # +10%
        "B": _hist(10, 12),   # +20%
        "C": _hist(10, 9),    # -10%
        "D": _hist(10, 13),   # +30%  (highest)
        "E": _hist(10, 8),    # -20%  (lowest)
    }
    sigs = {s.ticker: s for s in Momentum(lookback=1, skip=0, top_pct=0.2, bottom_pct=0.2).generate(histories, "2020-01-02")}
    assert sigs["D"].direction == "BUY"
    assert sigs["D"].conviction == 100
    assert sigs["E"].direction == "SELL"
    assert sigs["E"].conviction == 100
    assert sigs["A"].direction == "HOLD"
    assert sigs["B"].direction == "HOLD"
    assert sigs["C"].direction == "HOLD"


def test_insufficient_history_excluded():
    histories = {"A": _hist(10, 11), "B": pd.DataFrame({"date": ["2020-01-01"], "close": [10]})}
    sigs = Momentum(lookback=1, skip=0).generate(histories, "2020-01-02")
    assert {s.ticker for s in sigs} == {"A"}
