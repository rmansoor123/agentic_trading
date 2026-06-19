import pandas as pd
from barstore.store.barstore import BarStore
from barstore.paper.outcome import OutcomeEvaluator
from barstore.paper.journal import JOURNAL_COLUMNS


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    # AAA: enter 2020-01-03 open 100, exit 2020-01-06 close 110 -> +10%
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 99, "high": 99, "low": 99, "close": 99, "volume": 1, "source": "e", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-03", "open": 100, "high": 110, "low": 100, "close": 105, "volume": 1, "source": "e", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-06", "open": 108, "high": 112, "low": 108, "close": 110, "volume": 1, "source": "e", "ingested_at": "t"},
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    # SPY: enter 100, exit 105 -> +5%
    store.write_benchmark(pd.DataFrame([
        {"date": "2020-01-02", "open": 99, "high": 99, "low": 99, "close": 99, "volume": 1},
        {"date": "2020-01-03", "open": 100, "high": 106, "low": 100, "close": 102, "volume": 1},
        {"date": "2020-01-06", "open": 104, "high": 106, "low": 104, "close": 105, "volume": 1},
    ]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="e")
    store.mark_validated("t")
    return store


def _journal(rows):
    return pd.DataFrame(rows, columns=JOURNAL_COLUMNS)


def test_forward_return_abs_and_vs_benchmark(tmp_path):
    store = _store(tmp_path)
    j = _journal([{"as_of": "2020-01-02", "ticker": "AAA", "direction": "BUY",
                   "score": 10.0, "suggested_weight": 0.5, "entry_ref_price": 99.0, "stop": 92.0}])
    out = OutcomeEvaluator(store, horizon=2).evaluate(j)
    row = out.iloc[0]
    assert abs(row["forward_return"] - 0.10) < 1e-9       # 100 -> 110
    assert abs(row["benchmark_return"] - 0.05) < 1e-9     # 100 -> 105
    assert abs(row["excess_return"] - 0.05) < 1e-9
    assert bool(row["worked"]) is True                    # beat SPY


def test_insufficient_future_data_is_skipped(tmp_path):
    store = _store(tmp_path)
    # as_of on the last date -> no future bars
    j = _journal([{"as_of": "2020-01-06", "ticker": "AAA", "direction": "BUY",
                   "score": 10.0, "suggested_weight": 0.5, "entry_ref_price": 110.0, "stop": 101.0}])
    out = OutcomeEvaluator(store, horizon=2).evaluate(j)
    assert len(out) == 0
