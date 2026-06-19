import pytest
import pandas as pd
from barstore.adapters.base import DataSourceAdapter


class FakeAdapter(DataSourceAdapter):
    def fetch_eod(self, symbol, start, end):
        return pd.DataFrame(
            [{"date": "2020-01-02", "open": 10.0, "high": 11.0,
              "low": 9.0, "close": 10.5, "volume": 1000}]
        )

    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame(columns=["ex_date", "type", "value"])

    def fetch_metadata(self, symbol):
        return {"name": "Test", "exchange": "NASDAQ", "type": "common",
                "sector": "Tech", "industry": "Software"}

    def fetch_snapshot(self, symbols):
        return {s: 10.5 for s in symbols}


def test_cannot_instantiate_abstract_base():
    with pytest.raises(TypeError):
        DataSourceAdapter()


def test_concrete_adapter_satisfies_interface():
    a = FakeAdapter()
    eod = a.fetch_eod("AAPL", "2020-01-01", "2020-12-31")
    assert list(eod.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert a.fetch_metadata("AAPL")["sector"] == "Tech"
    assert a.fetch_snapshot(["AAPL"]) == {"AAPL": 10.5}
