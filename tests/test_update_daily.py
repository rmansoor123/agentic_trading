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
    ACTIONS = {"2020-01-08": [("AAA", "split", 2.0), ("CCC", "split", 4.0),
                              ("BBB", "dividend", 0.5)]}
    action_days: list = []

    def fetch_actions_bulk(self, day, exchange="US"):
        self.action_days.append(day)
        rows = [{"ticker": t, "ex_date": day, "type": k, "value": v}
                for t, k, v in self.ACTIONS.get(day, [])]
        return pd.DataFrame(rows, columns=["ticker", "ex_date", "type", "value"])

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


def test_bulk_update_records_splits_and_dividends(tmp_path):
    # the bulk path used to skip corporate actions entirely, so every split after the
    # initial ingest went unrecorded (SNDK 8:1 on 2026-11-20 read as an 89% crash)
    store = _store(tmp_path)
    update_daily.update_to_current_bulk(store, BulkAdapter(), end="2020-01-08", vendor="eodhd")
    ca = store._read_table("corporate_actions")
    got = {(r.ticker, r.ex_date, r.type, r.value) for r in ca.itertuples()}
    assert got == {("AAA", "2020-01-08", "split", 2.0), ("BBB", "2020-01-08", "dividend", 0.5)}
    # the split is applied: pre-split AAA closes are halved on read
    aaa = store.history("AAA", "0000-01-01", "2020-01-08", as_of="2020-01-08")
    assert aaa.loc[aaa["date"] == "2020-01-06", "close"].iloc[0] == 6.0


def test_refresh_actions_bulk_backfills_a_range_idempotently(tmp_path):
    store = _store(tmp_path)
    adapter = BulkAdapter()
    adapter.action_days = []
    n = update_daily.refresh_actions_bulk(store, adapter, "2020-01-04", "2020-01-08")
    assert adapter.action_days == ["2020-01-06", "2020-01-07", "2020-01-08"]   # weekdays only
    assert n == 2
    assert update_daily.refresh_actions_bulk(store, adapter, "2020-01-04", "2020-01-08") == 0
    assert len(store._read_table("corporate_actions")) == 2


def test_refresh_actions_bulk_replaces_a_redated_event_instead_of_doubling_it(tmp_path):
    # the vendor sometimes moves an ex-date by a day after the fact (LNOK 2026-09-10 ->
    # 09-09); keeping both would apply the split twice
    store = _store(tmp_path)
    store.write_corporate_actions(pd.DataFrame([
        {"ticker": "AAA", "ex_date": "2020-01-09", "type": "split", "value": 2.0},
        {"ticker": "BBB", "ex_date": "2019-06-01", "type": "split", "value": 2.0},   # a real earlier split
    ]))
    adapter = BulkAdapter()
    update_daily.refresh_actions_bulk(store, adapter, "2020-01-08", "2020-01-08")
    ca = store._read_table("corporate_actions")
    splits = sorted((r.ticker, r.ex_date) for r in ca[ca["type"] == "split"].itertuples())
    assert splits == [("AAA", "2020-01-08"), ("BBB", "2019-06-01")]


def test_refetch_last_replaces_the_last_stored_day_with_the_vendors_final_bars(tmp_path):
    store = _store(tmp_path)
    update_daily.update_to_current_bulk(store, BulkAdapter(), end="2020-01-07", vendor="eodhd")

    class Revised(BulkAdapter):
        DAYS = {"2020-01-07": [("AAA", 20.5), ("BBB", 21), ("SPY", 101)]}

    n = update_daily.update_to_current_bulk(store, Revised(), end="2020-01-07", vendor="eodhd",
                                            refetch_last=True)
    assert n == 2
    bars = store._read_table("bars")
    day = bars[bars["date"] == "2020-01-07"].set_index("ticker")["close"]
    assert day["AAA"] == 20.5 and len(day) == 2          # replaced, not duplicated
    bench = store.benchmark("0000-01-01", "2020-01-07", as_of="2020-01-07")
    assert bench.set_index("date").loc["2020-01-07", "close"] == 101


def test_without_refetch_an_up_to_date_store_fetches_nothing(tmp_path):
    store = _store(tmp_path)
    update_daily.update_to_current_bulk(store, BulkAdapter(), end="2020-01-07", vendor="eodhd")
    assert update_daily.update_to_current_bulk(store, BulkAdapter(), end="2020-01-07",
                                               vendor="eodhd") == 0


class _SplitHistory(DataSourceAdapter):
    """The vendor's per-ticker history; `fetched` records what was asked for."""
    def __init__(self, closes):
        self.closes, self.fetched = closes, []

    def fetch_eod(self, symbol, start, end):
        self.fetched.append(symbol)
        return pd.DataFrame([{"date": d, "open": c, "high": c, "low": c, "close": c, "volume": 4000}
                             for d, c in self.closes.items() if start <= d <= end], columns=BARCOLS)

    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame()

    def fetch_snapshot(self, symbols):
        return {}

    def fetch_metadata(self, symbol):
        return {}


def _split_store(tmp_path, friday):
    store = BarStore(str(tmp_path))
    store.write_bars(_bars([("EMB", "2026-11-12", 79), ("EMB", "2026-11-13", friday), ("EMB", "2026-11-16", 19),
                            ("EMB", "2026-11-17", 19), ("OTH", "2026-11-13", 5), ("OTH", "2026-11-16", 50)]))
    store.write_corporate_actions(pd.DataFrame([{"ticker": "EMB", "ex_date": "2026-11-16", "type": "split",
                                                 "value": 4.0}]))
    return store


def test_a_bar_mangled_by_a_split_is_corrected(tmp_path):
    store = _split_store(tmp_path, friday=315)
    vendor = _SplitHistory({"2026-11-12": 79, "2026-11-13": 78.7, "2026-11-16": 19, "2026-11-17": 19})
    assert update_daily.repair_split_bars(store, vendor, "2026-11-17") == ["EMB"]
    b = BarStore(str(tmp_path))._read_table("bars")
    assert b[(b.ticker == "EMB") & (b.date == "2026-11-13")][["close", "volume"]].values.tolist() == [[78.7, 4000]]
    assert len(b) == 6 and vendor.fetched == ["EMB"]           # no split, not checked


def test_a_worse_vendor_history_is_not_taken(tmp_path):
    store = _split_store(tmp_path, friday=78.7)
    vendor = _SplitHistory({"2026-11-12": 79, "2026-11-13": 315, "2026-11-16": 19, "2026-11-17": 19})
    assert update_daily.repair_split_bars(store, vendor, "2026-11-17") == []
    b = store._read_table("bars")
    assert b[(b.ticker == "EMB") & (b.date == "2026-11-13")]["close"].item() == 78.7


def test_old_splits_cost_no_calls(tmp_path):
    vendor = _SplitHistory({})
    assert update_daily.repair_split_bars(_split_store(tmp_path, 315), vendor, "2026-12-24") == []
    assert vendor.fetched == []


def test_dividends_are_downloaded_again_after_a_split(tmp_path):
    from barstore.store.barstore import BarStore
    s = BarStore(str(tmp_path))
    rows = [("A", "2026-06-01", "dividend", 0.5), ("A", "2026-12-20", "split", 2.0), ("B", "2026-06-01", "dividend", 0.5), ("B", "2026-10-01", "split", 2.0)]
    s.write_corporate_actions(pd.DataFrame(rows, columns=["ticker", "ex_date", "type", "value"]))

    class Vendor:
        def fetch_corporate_actions(self, t):
            assert t == "A"                          # B split too long ago
            return pd.DataFrame([("2026-06-01", "dividend", 0.25), ("2026-12-20", "split", 9.0)], columns=["ex_date", "type", "value"])
    assert update_daily.restate_dividends(s, Vendor(), "2026-12-29") == ["A"]
    x = s._read_table("corporate_actions").set_index(["ticker", "type"])["value"]
    assert (x["A", "dividend"], x["A", "split"], x["B", "dividend"], len(x)) == (0.25, 2.0, 0.5, 4)
