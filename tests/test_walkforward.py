import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.backtest.walkforward import walk_forward


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"
    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 100, {}, self.name, as_of)


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": d, "open": 100, "high": 100, "low": 100,
         "close": 100, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for d in ["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"]
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-07", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_walk_forward_reports_is_and_oos_separately(tmp_path):
    eng = BacktestEngine(StrategyRunner(_store(tmp_path), lookback=10), initial_cash=10000.0)
    splits = [("2020-01-01", "2020-01-03", "2020-01-06", "2020-01-31")]
    results = walk_forward(eng, lambda: AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), splits)
    assert len(results) == 1
    is_curve = results[0]["in_sample"].equity_curve
    oos_curve = results[0]["out_of_sample"].equity_curve
    assert list(is_curve["date"]) == ["2020-01-02", "2020-01-03"]
    assert list(oos_curve["date"]) == ["2020-01-06", "2020-01-07"]
