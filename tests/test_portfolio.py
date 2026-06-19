import pytest
from barstore.backtest.portfolio import PortfolioConstructor, EqualWeightTopN
from barstore.strategy.signal import Signal, Direction


def _sig(ticker, direction, conviction):
    return Signal(ticker, direction, conviction, {}, "s", "2020-01-02")


def test_abc_cannot_instantiate():
    with pytest.raises(TypeError):
        PortfolioConstructor()


def test_top_n_picks_highest_conviction_buys_equal_weight():
    signals = [_sig("A", Direction.BUY, 90), _sig("B", Direction.BUY, 70),
               _sig("C", Direction.BUY, 80), _sig("D", Direction.SELL, 99)]
    w = EqualWeightTopN(2).target_weights(signals)
    assert w == {"A": 0.5, "C": 0.5}        # top-2 by conviction; SELL ignored


def test_fewer_buys_than_n_leaves_rest_in_cash():
    w = EqualWeightTopN(4).target_weights([_sig("A", Direction.BUY, 50)])
    assert w == {"A": 0.25}                  # 1/n each; remainder is cash


def test_no_buys_returns_empty():
    assert EqualWeightTopN(3).target_weights([_sig("A", Direction.HOLD, 0)]) == {}
