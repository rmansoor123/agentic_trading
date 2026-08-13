"""The read-path cache must never serve stale data after a write."""
import pandas as pd

from barstore.store.barstore import BarStore

COLS = ["ticker", "date", "open", "high", "low", "close", "volume", "source", "ingested_at"]


def _bars(rows):
    return pd.DataFrame(rows, columns=COLS)


def _row(t, d, c):
    return {"ticker": t, "date": d, "open": c, "high": c, "low": c, "close": c,
            "volume": 1000, "source": "t", "ingested_at": "t"}


def _validated_store(tmp_path, rows):
    store = BarStore(str(tmp_path))
    store.write_bars(_bars(rows))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-12-31", history_range="2020", vendor="t")
    store.mark_validated("t")
    return store


def test_write_invalidates_bars_cache(tmp_path):
    store = _validated_store(tmp_path, [_row("AAA", "2020-01-02", 10), _row("AAA", "2020-01-03", 11)])
    assert len(store.history("AAA", "2020-01-01", "2020-12-31", as_of="2020-12-31")) == 2

    # rewrite with an extra bar + a new ticker; cached reads must reflect it
    store.write_bars(_bars([_row("AAA", "2020-01-02", 10), _row("AAA", "2020-01-03", 11),
                            _row("AAA", "2020-01-06", 12), _row("BBB", "2020-01-06", 5)]))
    assert len(store.history("AAA", "2020-01-01", "2020-12-31", as_of="2020-12-31")) == 3
    assert set(store.universe("2020-12-31")) == {"AAA", "BBB"}


def test_meta_cache_reflects_mark_validated(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(_bars([_row("AAA", "2020-01-02", 10)]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020", history_range="2020", vendor="t")
    # not validated yet -> meta cache must show None
    assert store.store_meta()["last_validated_at"] is None
    store.mark_validated("ts-1")
    assert store.store_meta()["last_validated_at"] == "ts-1"   # cache updated, not stale


def test_ticker_index_isolates_tickers(tmp_path):
    store = _validated_store(tmp_path, [
        _row("AAA", "2020-01-02", 10), _row("BBB", "2020-01-02", 20),
        _row("AAA", "2020-01-03", 11), _row("BBB", "2020-01-03", 21)])
    a = store.history("AAA", "2020-01-01", "2020-12-31", as_of="2020-12-31")
    assert list(a["ticker"].unique()) == ["AAA"] and list(a["date"]) == ["2020-01-02", "2020-01-03"]
    assert store.dollar_volume("BBB", "2020-12-31", window=2) == (20 * 1000 + 21 * 1000) / 2
