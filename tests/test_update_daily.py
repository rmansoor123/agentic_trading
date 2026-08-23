"""Step 3: incremental daily updater — append only new bars since each ticker's last date."""
import pandas as pd

import update_daily
from barstore.store.barstore import BarStore
from barstore.adapters.base import DataSourceAdapter

BARCOLS = ["date", "open", "high", "low", "close", "volume"]


def _bars(rows):
    return pd.DataFrame([{"ticker": t, "date": d, "open": c, "high": c, "low": c,
                          "close": c, "volume": 1000, "source": "eodhd", "ingested_at": "old"}
                         for t, d, c in rows])


class StubAdapter(DataSourceAdapter):
    """Returns bars only within [start, end] from a fixed calendar of future days."""
    FUTURE = {"2020-01-07": 20, "2020-01-08": 21}

    def fetch_eod(self, symbol, start, end):
        rows = [{"date": d, "open": c, "high": c, "low": c, "close": c, "volume": 5000}
                for d, c in self.FUTURE.items() if start <= d <= end]
        return pd.DataFrame(rows, columns=BARCOLS)

    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame(columns=["ex_date", "type", "value"])

    def fetch_snapshot(self, symbols):
        return {}

    def fetch_metadata(self, symbol):               # not used by the daily updater
        return {}


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(_bars([("AAA", "2020-01-02", 10), ("AAA", "2020-01-06", 12),
                            ("BBB", "2020-01-02", 30), ("BBB", "2020-01-06", 33)]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_benchmark(pd.DataFrame([{"date": "2020-01-06", "open": 100, "high": 100,
                                         "low": 100, "close": 100, "volume": 1}]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020-01-02..2020-01-06", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_appends_new_bars_and_stays_validated(tmp_path):
    store = _store(tmp_path)
    n = update_daily.update_to_current(store, StubAdapter(), end="2020-01-08",
                                       vendor="eodhd", per_call_sleep=0.0)
    assert n == 2                                   # AAA + BBB got new bars
    assert store.store_meta()["last_validated_at"] is not None
    aaa = store.history("AAA", "0000-01-01", "2020-01-08", as_of="2020-01-08")
    assert list(aaa["date"]) == ["2020-01-02", "2020-01-06", "2020-01-07", "2020-01-08"]
    assert store.store_meta()["universe_asof"] == "2020-01-08"


class BulkAdapter(DataSourceAdapter):
    DAYS = {"2020-01-07": [("AAA", 20), ("BBB", 21), ("SPY", 100)],
            "2020-01-08": [("AAA", 22), ("CCC", 99)]}

    def fetch_eod_bulk(self, day, exchange="US"):
        rows = [{"ticker": t, "date": day, "open": c, "high": c, "low": c, "close": c, "volume": 5000}
                for t, c in self.DAYS.get(day, [])]
        return pd.DataFrame(rows, columns=["ticker", "date", "open", "high", "low", "close", "volume"])

    def fetch_eod(self, s, a, b):
        return pd.DataFrame()

    def fetch_corporate_actions(self, s):
        return pd.DataFrame(columns=["ex_date", "type", "value"])

    def fetch_snapshot(self, s):
        return {}

    def fetch_metadata(self, s):
        return {}


def test_bulk_update_appends_universe_only(tmp_path):
    store = _store(tmp_path)
    n = update_daily.update_to_current_bulk(store, BulkAdapter(), end="2020-01-08", vendor="eodhd")
    assert n == 2                                   # AAA + BBB (SPY -> benchmark, CCC not in universe)
    aaa = store.history("AAA", "0000-01-01", "2020-01-08", as_of="2020-01-08")
    assert list(aaa["date"]) == ["2020-01-02", "2020-01-06", "2020-01-07", "2020-01-08"]
    assert "2020-01-07" in list(store.history("BBB", "0000-01-01", "2020-01-08", as_of="2020-01-08")["date"])
    assert "CCC" not in set(store._read_table("bars")["ticker"])   # excluded (not in universe)
    assert "2020-01-07" in list(store.benchmark("0000-01-01", "2020-01-08", as_of="2020-01-08")["date"])
    assert store.store_meta()["last_validated_at"] is not None


def test_idempotent_when_already_current(tmp_path):
    store = _store(tmp_path)
    update_daily.update_to_current(store, StubAdapter(), end="2020-01-08", vendor="eodhd", per_call_sleep=0.0)
    n2 = update_daily.update_to_current(store, StubAdapter(), end="2020-01-08", vendor="eodhd", per_call_sleep=0.0)
    assert n2 == 0                                  # nothing new to fetch
    aaa = store.history("AAA", "0000-01-01", "2020-01-08", as_of="2020-01-08")
    assert len(aaa) == 4                            # no duplicates
