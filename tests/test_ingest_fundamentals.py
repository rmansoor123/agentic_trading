"""Task 3: fundamentals ingest pass — populate securities fundamentals in place."""
import pandas as pd

import ingest_fundamentals
from barstore.store.barstore import BarStore
from barstore.adapters.base import DataSourceAdapter


class StubFundAdapter(DataSourceAdapter):
    def fetch_eod(self, s, a, b):
        return pd.DataFrame()

    def fetch_corporate_actions(self, s):
        return pd.DataFrame(columns=["ex_date", "type", "value"])

    def fetch_snapshot(self, syms):
        return {}

    def fetch_metadata(self, symbol):
        return {"name": symbol, "exchange": "NASDAQ", "type": "common",
                "sector": "Technology", "industry": "Software",
                "market_cap": 1.5e12, "shares_outstanding": 5e9}


def _validated_store_with_securities(tmp_path, tickers):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": t, "date": "2020-01-02", "open": 10, "high": 10, "low": 10,
         "close": 10, "volume": 1000, "source": "t", "ingested_at": "t"} for t in tickers]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame([
        {"ticker": t, "name": t, "exchange": "NASDAQ", "type": "common", "sector": "",
         "industry": "", "first_date": "2020-01-02", "last_date": "2020-01-02",
         "is_active": True, "market_cap": 0.0, "shares_outstanding": 0.0} for t in tickers]))
    store.set_meta(universe_asof="2020-01-02", history_range="2020", vendor="t")
    store.mark_validated("t")
    return store


def test_update_fundamentals_fills_securities(tmp_path):
    store = _validated_store_with_securities(tmp_path, ["AAA", "BBB"])
    n = ingest_fundamentals.update_fundamentals(store, StubFundAdapter(), ["AAA", "BBB"], sleep_s=0.0)
    assert n == 2
    sec = store._read_table("securities").set_index("ticker")
    assert sec.loc["AAA", "market_cap"] == 1.5e12
    assert sec.loc["AAA", "sector"] == "Technology"
    assert sec.loc["BBB", "shares_outstanding"] == 5e9
    # updating fundamentals must NOT un-validate the store
    assert store.store_meta()["last_validated_at"] is not None


def test_update_fundamentals_skips_unknown_and_preserves_others(tmp_path):
    store = _validated_store_with_securities(tmp_path, ["AAA"])
    n = ingest_fundamentals.update_fundamentals(store, StubFundAdapter(), ["AAA", "ZZZ"], sleep_s=0.0)
    assert n == 1  # ZZZ not in store -> skipped
    sec = store._read_table("securities").set_index("ticker")
    assert "ZZZ" not in sec.index
    assert sec.loc["AAA", "sector"] == "Technology"


def test_only_missing_does_not_refetch_filled(tmp_path):
    """The budget saver: tickers that already have a market_cap are never re-fetched."""
    store = _validated_store_with_securities(tmp_path, ["AAA", "BBB"])
    secs = store._read_table("securities").copy()
    secs.loc[secs["ticker"] == "AAA", "market_cap"] = 5e11   # AAA already has a market cap
    store.write_securities(secs)

    calls = []

    class Counting(StubFundAdapter):
        def fetch_metadata(self, symbol):
            calls.append(symbol)
            return super().fetch_metadata(symbol)

    n = ingest_fundamentals.update_fundamentals(store, Counting(), ["AAA", "BBB"],
                                                sleep_s=0.0, only_missing=True)
    assert calls == ["BBB"]      # AAA skipped -> zero wasted API calls
    assert n == 1
