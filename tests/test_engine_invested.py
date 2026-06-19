import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"
    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 100, {}, self.name, as_of)


def _bar(date, o, c):
    return {"ticker": "AAA", "date": date, "open": o, "high": max(o, c), "low": min(o, c),
            "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}


def test_equity_curve_has_invested_column(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([_bar("2020-01-02", 100, 100),
                                   _bar("2020-01-03", 100, 110)]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-03", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    assert "invested" in res.equity_curve.columns
    # day 1: all cash -> invested 0 ; day 2: bought 100 sh @100, close 110 -> invested 11000
    assert list(res.equity_curve["invested"]) == [0.0, 11000.0]
