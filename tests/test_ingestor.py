import pandas as pd
from barstore.adapters.base import DataSourceAdapter
from barstore.store.barstore import BarStore
from barstore.ingest.ingestor import Ingestor


class StubAdapter(DataSourceAdapter):
    def fetch_eod(self, symbol, start, end):
        return pd.DataFrame([
            {"date": "2020-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 1000},
            {"date": "2020-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 1000},
        ])
    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame([{"ex_date": "2020-01-03", "type": "dividend", "value": 0.1}])
    def fetch_metadata(self, symbol):
        return {"name": symbol, "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW"}
    def fetch_snapshot(self, symbols):
        return {s: 10.0 for s in symbols}


def test_ingestor_populates_all_tables_and_sets_meta(tmp_path):
    store = BarStore(str(tmp_path))
    ing = Ingestor(adapter=StubAdapter(), store=store, source_name="eodhd",
                   start="2020-01-01", end="2020-01-03", ingested_at="2026-06-18T00:00:00")
    universe = pd.DataFrame([
        {"ticker": "AAA", "name": "Alpha", "exchange": "NASDAQ", "type": "common"},
    ])
    ing.run(universe, benchmark_symbol="SPY")

    bars = store._read_table("bars")
    assert set(bars["ticker"]) == {"AAA"}
    assert bars.iloc[0]["source"] == "eodhd"
    assert store._read_table("corporate_actions").iloc[0]["type"] == "dividend"
    sec = store._read_table("securities").set_index("ticker")
    assert sec.loc["AAA", "sector"] == "Tech"
    assert sec.loc["AAA", "first_date"] == "2020-01-02"
    assert len(store._read_table("benchmark")) == 2          # SPY bars
    assert store.store_meta()["survivorship_biased"] is True
