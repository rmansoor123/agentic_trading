import pandas as pd
from barstore.adapters.base import DataSourceAdapter
from barstore.ingest.universe import build_universe
from barstore.ingest.ingestor import Ingestor
from barstore.store.barstore import BarStore
from barstore.validate.validator import QualityValidator
from pathlib import Path

FIX = Path(__file__).parent / "fixtures"


class StubAdapter(DataSourceAdapter):
    def fetch_eod(self, symbol, start, end):
        return pd.DataFrame([
            {"date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 500000},
            {"date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 500000},
            {"date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 500000},
        ])
    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame([{"ex_date": "2020-01-06", "type": "split", "value": 2.0}])
    def fetch_metadata(self, symbol):
        return {"name": symbol, "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW"}
    def fetch_snapshot(self, symbols):
        return {s: 12.0 for s in symbols}


def test_full_pipeline_point_in_time_and_flagged(tmp_path):
    # 1. universe from the NASDAQ Trader fixtures
    uni = build_universe((FIX / "nasdaqlisted_sample.txt").read_text(),
                         (FIX / "otherlisted_sample.txt").read_text())
    uni = uni[uni["ticker"] == "AAPL"]

    # 2. ingest
    store = BarStore(str(tmp_path))
    Ingestor(StubAdapter(), store, "eodhd", "2020-01-01", "2020-01-06",
             "2026-06-18T00:00:00").run(uni, benchmark_symbol="SPY")

    # 3. validate gate
    report = QualityValidator(max_daily_return=0.5).validate(
        store._read_table("bars"), store._read_table("corporate_actions"))
    assert report.passed and "AAPL" not in report.quarantined
    store.mark_validated("2026-06-18T01:00:00")

    # 4. point-in-time query: split applied only when known
    after = store.history("AAPL", "2020-01-01", "2020-01-06", as_of="2020-01-06").set_index("date")
    assert after.loc["2020-01-02", "close"] == 5.0
    before = store.history("AAPL", "2020-01-01", "2020-01-06", as_of="2020-01-03").set_index("date")
    assert before.loc["2020-01-02", "close"] == 10.0
    assert "2020-01-06" not in before.index

    # 5. survivorship flag intact end-to-end
    assert store.is_survivorship_biased() is True
