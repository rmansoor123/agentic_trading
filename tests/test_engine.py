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


def _store(tmp_path, bars):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame(bars))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof=bars[-1]["date"], history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def _bar(date, o, c):
    return {"ticker": "AAA", "date": date, "open": o, "high": max(o, c), "low": min(o, c),
            "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}


def test_buys_next_open_and_tracks_equity(tmp_path):
    # d1 o100 c100 ; d2 o100 c110 ; d3 o110 c120
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100),
                              _bar("2020-01-03", 100, 110),
                              _bar("2020-01-06", 110, 120)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    assert list(res.equity_curve["equity"]) == [10000.0, 11000.0, 12000.0]
    assert abs(res.net_return - 0.2) < 1e-9
    assert res.num_trades == 1
    assert res.max_drawdown == 0.0
    # the single fill is on d2 (next open after the d1 signal), 100 shares @ 100
    row = res.trade_log.iloc[0]
    assert row["date"] == "2020-01-03" and row["side"] == "BUY"
    assert row["shares"] == 100 and row["price"] == 100.0


def test_no_lookahead_single_day_cannot_fill(tmp_path):
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    assert res.num_trades == 0                       # a day-1 signal has no next bar to fill at
    assert list(res.equity_curve["equity"]) == [10000.0]


def test_gross_beats_net_by_costs(tmp_path):
    # 2-day flat series isolates the buy commission: d1 o100 c100 ; d2 o100 c100
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100), _bar("2020-01-03", 100, 100)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    gross, net = eng.run_gross_and_net(AlwaysBuy(), EqualWeightTopN(1),
                                       CostModel(commission_bps=10.0, slippage_bps=0.0),
                                       "2020-01-01", "2020-12-31")
    assert gross.net_return == 0.0                   # flat, no costs
    assert net.total_costs == 10.0                   # 0.1% of a 10000 buy
    assert net.net_return < gross.net_return
