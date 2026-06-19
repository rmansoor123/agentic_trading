import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine, BacktestResult
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.backtest.sensitivity import parameter_sensitivity, is_significant


class Toggle(PerTickerStrategy):
    """BUYs only when active=True, else always HOLD (no trades)."""
    name = "toggle"
    def __init__(self, active=True):
        super().__init__(active=active)
    def signal_for(self, ticker, history, as_of):
        d = Direction.BUY if self.params["active"] else Direction.HOLD
        return Signal(ticker, d, 100, {}, self.name, as_of)


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": d, "open": 100, "high": 130, "low": 100,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for d, c in [("2020-01-02", 100), ("2020-01-03", 110), ("2020-01-06", 120)]
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_is_significant_threshold():
    res = BacktestResult(pd.DataFrame(), pd.DataFrame(), 0.1, 0.0, 3, 0.0)
    assert is_significant(res, min_trades=3) is True
    assert is_significant(res, min_trades=5) is False


def test_sensitivity_returns_metric_per_combo_and_flags_fragile(tmp_path):
    eng = BacktestEngine(StrategyRunner(_store(tmp_path), lookback=10), initial_cash=10000.0)
    report = parameter_sensitivity(
        lambda **p: Toggle(**p),
        grid=[{"active": True}, {"active": False}],
        engine=eng, constructor=EqualWeightTopN(1), cost_model=CostModel.zero(),
        start="2020-01-01", end="2020-12-31",
    )
    assert len(report.metrics) == 2
    # active=True profits on the uptrend; active=False never trades -> 0.0
    vals = sorted(report.metrics.values())
    assert vals[0] == 0.0 and vals[1] > 0.0
    assert report.fragile is True            # collapses outside one setting
