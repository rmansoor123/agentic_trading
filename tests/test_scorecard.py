import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.eval.scorecard import Scorecard


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"
    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 100, {}, self.name, as_of)


def _bar(date, o, c):
    return {"ticker": "AAA", "date": date, "open": o, "high": max(o, c), "low": min(o, c),
            "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}


def test_scorecard_from_result(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([_bar("2020-01-02", 100, 100),
                                   _bar("2020-01-03", 100, 110),
                                   _bar("2020-01-06", 110, 120)]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")

    bench_series = pd.DataFrame({"date": ["2020-01-02", "2020-01-06"], "close": [100.0, 105.0]})
    sc = Scorecard.from_result(res, bench_series, periods_per_year=1, rf=0.0)

    assert abs(sc.net_return - 0.2) < 1e-9
    assert sc.num_trades == 1
    assert abs(sc.benchmark_return - 0.05) < 1e-9       # SPY 100 -> 105
    assert sc.max_drawdown == 0.0
    assert list(sc.equity_series["equity"]) == [10000.0, 11000.0, 12000.0]
    assert list(sc.drawdown_series["drawdown"]) == [0.0, 0.0, 0.0]
    assert isinstance(sc.verdict, str)
    assert sc.exposure > 0.0                              # capital was deployed
