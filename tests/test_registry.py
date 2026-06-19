import pytest
import pandas as pd
from barstore.strategy.registry import StrategyRegistry
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction


class Dummy(PerTickerStrategy):
    name = "dummy"

    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.HOLD, 0, {}, self.name, as_of)


def test_register_get_and_names():
    reg = StrategyRegistry()
    reg.register(Dummy())
    assert reg.get("dummy").name == "dummy"
    assert reg.names() == ["dummy"]


def test_get_unknown_raises():
    reg = StrategyRegistry()
    with pytest.raises(KeyError):
        reg.get("nope")
