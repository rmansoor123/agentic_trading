"""Task 2: expanded fundamentals (valuation fields) in schema + adapter + tolerant write."""
import pandas as pd

from barstore.store import schema
from barstore.store.barstore import BarStore
from barstore.adapters.eodhd import EODHDAdapter


class _Resp:
    def __init__(self, p):
        self._p = p

    def raise_for_status(self):
        pass

    def json(self):
        return self._p


def test_securities_has_valuation_fields():
    for c in ["pe", "peg", "pb", "ps", "ev_ebitda", "profit_margin", "roe",
              "dividend_yield", "eps", "eps_est_next_year", "analyst_target"]:
        assert c in schema.SECURITIES_COLUMNS


def test_fetch_metadata_includes_valuation():
    payload = {
        "General": {"Name": "Apple", "Type": "Common Stock"},
        "Highlights": {"PERatio": 20, "ProfitMargin": 0.25, "ReturnOnEquityTTM": 0.3,
                       "WallStreetTargetPrice": 250, "DividendYield": 0.01},
        "Valuation": {"PriceBookMRQ": 3, "PriceSalesTTM": 5, "EnterpriseValueEbitda": 12},
    }
    a = EODHDAdapter("tok", http_get=lambda *ar, **k: _Resp(payload))
    m = a.fetch_metadata("AAPL")
    assert m["pe"] == 20.0 and m["pb"] == 3.0 and m["roe"] == 0.3
    assert m["analyst_target"] == 250.0 and m["ev_ebitda"] == 12.0


def test_write_securities_fills_missing_valuation_columns(tmp_path):
    # a caller that omits the new columns still writes cleanly (defaults 0.0)
    store = BarStore(str(tmp_path))
    store.write_securities(pd.DataFrame([{
        "ticker": "AAA", "name": "A", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
        "industry": "SW", "first_date": "2020", "last_date": "2020", "is_active": True,
        "market_cap": 1e9, "shares_outstanding": 1e6}]))
    row = store._read_table("securities").iloc[0]
    assert row["pe"] == 0.0 and row["analyst_target"] == 0.0
