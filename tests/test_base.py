import pytest
import pandas as pd
from barstore.strategy.base import Strategy, PerTickerStrategy
from barstore.strategy.signal import Signal, Direction


def test_strategy_is_abstract():
    with pytest.raises(TypeError):
        Strategy()


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"

    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 50, {}, self.name, as_of)


class SkipB(PerTickerStrategy):
    name = "skip_b"

    def signal_for(self, ticker, history, as_of):
        if ticker == "B":
            return None
        return Signal(ticker, Direction.HOLD, 0, {}, self.name, as_of)


def test_per_ticker_loops_over_histories_and_stores_params():
    histories = {"A": pd.DataFrame({"close": [1]}), "B": pd.DataFrame({"close": [1]})}
    sigs = AlwaysBuy(foo=3).generate(histories, "2020-01-06")
    assert {s.ticker for s in sigs} == {"A", "B"}
    assert all(s.direction == "BUY" for s in sigs)
    assert AlwaysBuy(foo=3).params["foo"] == 3


def test_per_ticker_skips_none_results():
    histories = {"A": pd.DataFrame({"close": [1]}), "B": pd.DataFrame({"close": [1]})}
    sigs = SkipB().generate(histories, "2020-01-06")
    assert {s.ticker for s in sigs} == {"A"}
