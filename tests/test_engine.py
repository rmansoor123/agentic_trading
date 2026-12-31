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


def test_split_in_window_keeps_equity_continuous(tmp_path):
    # 2:1 split ex 2020-01-03; raw prices halve at the split. The consistent
    # as_of=end adjusted basis must produce a CONTINUOUS equity curve (no fake -50%).
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([_bar("2020-01-02", 100, 100),
                                   _bar("2020-01-03", 50, 50),
                                   _bar("2020-01-06", 50, 55)]))
    store.write_corporate_actions(pd.DataFrame(
        [{"ticker": "AAA", "ex_date": "2020-01-03", "type": "split", "value": 2.0}]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    eq = list(res.equity_curve["equity"])
    # no day-over-day collapse: each step holds at least 90% of the prior (no split break)
    assert all(eq[i + 1] >= eq[i] * 0.9 for i in range(len(eq) - 1))
    assert abs(res.net_return - 0.1) < 1e-9          # 50 -> 55 on the held position


def test_gap_marks_held_position_at_last_known_close(tmp_path):
    # AAA gaps on the last day; BBB defines the calendar. The held AAA shares must be
    # valued at the carried-forward close, not zero.
    store = BarStore(str(tmp_path))
    rows = []
    for d in ["2020-01-02", "2020-01-03", "2020-01-06"]:
        rows.append({"ticker": "BBB", "date": d, "open": 100, "high": 100, "low": 100,
                     "close": 100, "volume": 100000, "source": "eodhd", "ingested_at": "t"})
    for d in ["2020-01-02", "2020-01-03"]:           # AAA missing 2020-01-06 (gap)
        rows.append({"ticker": "AAA", "date": d, "open": 100, "high": 100, "low": 100,
                     "close": 100, "volume": 100000, "source": "eodhd", "ingested_at": "t"})
    store.write_bars(pd.DataFrame(rows))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(2), CostModel.zero(), "2020-01-01", "2020-12-31")
    # bought 50 AAA + 50 BBB @100 on 2020-01-03; on the gap day equity stays 10000
    # (AAA carried at 100), not 5000 (AAA at 0)
    assert list(res.equity_curve["equity"]) == [10000.0, 10000.0, 10000.0]


def test_gross_beats_net_by_costs(tmp_path):
    # 2-day flat series isolates the buy commission: d1 o100 c100 ; d2 o100 c100
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100), _bar("2020-01-03", 100, 100)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    gross, net = eng.run_gross_and_net(AlwaysBuy(), EqualWeightTopN(1),
                                       CostModel(commission_bps=10.0, slippage_bps=0.0),
                                       "2020-01-01", "2020-12-31")
    assert gross.net_return == 0.0                   # flat, no costs
    assert net.total_costs == 9.9                    # 0.1% of 99 shares: the 100th would not leave cash for the fee
    assert (net.equity_curve["equity"] - net.equity_curve["invested"]).min() >= 0
    assert net.net_return < gross.net_return
