"""ETFs report AUM (ETF_Data.TotalAssets), not market cap — use it as the size proxy."""
from barstore.adapters.eodhd import EODHDAdapter


class _Resp:
    def __init__(self, payload):
        self._p = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._p


def test_fetch_metadata_uses_etf_aum_when_no_market_cap():
    payload = {
        "General": {"Name": "SPDR S&P 500 ETF", "Type": "ETF", "Exchange": "NYSE ARCA"},
        "Highlights": {},                                  # ETFs have no MarketCapitalization
        "ETF_Data": {"TotalAssets": 824000000000.0},       # ... they report AUM
    }
    adapter = EODHDAdapter("tok", http_get=lambda *a, **k: _Resp(payload))
    m = adapter.fetch_metadata("SPY")
    assert m["market_cap"] == 824000000000.0
    assert m["type"] == "ETF"


def test_fetch_metadata_prefers_real_market_cap_over_aum():
    payload = {
        "General": {"Name": "Apple Inc.", "Type": "Common Stock"},
        "Highlights": {"MarketCapitalization": 3.5e12},
        "SharesStats": {"SharesOutstanding": 15e9},
        "ETF_Data": {"TotalAssets": 999.0},                # ignored for a real stock
    }
    adapter = EODHDAdapter("tok", http_get=lambda *a, **k: _Resp(payload))
    m = adapter.fetch_metadata("AAPL")
    assert m["market_cap"] == 3.5e12
