import pytest
import pandas as pd
from barstore.store.barstore import BarStore, StoreNotValidatedError


def _seed(tmp_path):
    store = BarStore(str(tmp_path))
    bars = pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 100000, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 100000, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 100000, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "BBB", "date": "2020-01-02", "open": 2, "high": 2, "low": 2, "close": 2, "volume": 100, "source": "eodhd", "ingested_at": "t"},
    ])
    store.write_bars(bars)
    store.write_corporate_actions(pd.DataFrame(
        [{"ticker": "AAA", "ex_date": "2020-01-06", "type": "split", "value": 2.0}]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "Alpha", "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW", "first_date": "2020-01-02", "last_date": "2020-01-06", "is_active": True, "market_cap": 0.0, "shares_outstanding": 0.0},
        {"ticker": "BBB", "name": "Beta", "exchange": "NYSE", "type": "common", "sector": "Energy", "industry": "Oil", "first_date": "2020-01-02", "last_date": "2020-01-02", "is_active": True, "market_cap": 0.0, "shares_outstanding": 0.0},
    ]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020-2020", vendor="eodhd")
    return store


def test_query_refused_until_validated(tmp_path):
    store = _seed(tmp_path)
    with pytest.raises(StoreNotValidatedError):
        store.history("AAA", "2020-01-01", "2020-01-06", as_of="2020-01-06")


def test_history_is_point_in_time_adjusted(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    h = store.history("AAA", "2020-01-01", "2020-01-06", as_of="2020-01-06").set_index("date")
    # split known by as_of -> 01-02 close halved
    assert h.loc["2020-01-02", "close"] == 5.0
    # as_of before the split -> not applied, and future bar excluded
    h2 = store.history("AAA", "2020-01-01", "2020-01-06", as_of="2020-01-03").set_index("date")
    assert h2.loc["2020-01-02", "close"] == 10.0
    assert "2020-01-06" not in h2.index


def test_universe_filters_by_dollar_volume(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    # BBB: price 2 * vol 100 = $200 dollar volume -> filtered out at $1M threshold
    names = store.universe(as_of="2020-01-06", min_price=1.0, min_dollar_volume=1_000_000)
    assert "AAA" in names
    assert "BBB" not in names


def test_metadata_and_benchmark_and_snapshot(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    assert store.metadata("AAA")["sector"] == "Tech"


def test_metadata_refused_until_validated(tmp_path):
    store = _seed(tmp_path)
    with pytest.raises(StoreNotValidatedError):
        store.metadata("AAA")


def test_history_unknown_ticker_returns_empty(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    h = store.history("ZZZ", "2020-01-01", "2020-01-06", as_of="2020-01-06")
    assert h.empty


def test_benchmark_is_point_in_time_total_return_adjusted(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_benchmark(pd.DataFrame([
        {"date": "2020-01-02", "open": 100, "high": 100, "low": 100, "close": 100, "volume": 1},
        {"date": "2020-01-03", "open": 101, "high": 101, "low": 101, "close": 101, "volume": 1},
        {"date": "2020-01-06", "open": 102, "high": 102, "low": 102, "close": 102, "volume": 1},
    ]))
    store.write_corporate_actions(pd.DataFrame([
        {"ticker": "SPY", "ex_date": "2020-01-06", "type": "dividend", "value": 1.0},
    ]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020-2020",
                   vendor="eodhd", benchmark_symbol="SPY")
    store.mark_validated("t")
    # dividend known by as_of -> prior close (raw 101) adjusted by (101-1)/101
    b = store.benchmark("2020-01-01", "2020-01-06", as_of="2020-01-06").set_index("date")
    ratio = (101 - 1) / 101
    assert abs(b.loc["2020-01-03", "close"] - 101 * ratio) < 1e-9
    # dividend not yet known -> raw, and future bar excluded (point-in-time)
    b2 = store.benchmark("2020-01-01", "2020-01-06", as_of="2020-01-03").set_index("date")
    assert b2.loc["2020-01-03", "close"] == 101.0
    assert "2020-01-06" not in b2.index
