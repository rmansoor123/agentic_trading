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


def test_fetch_etf_holdings_maps_codes_and_percent_weights():
    payload = {
        "AAPL.US": {"Code": "AAPL", "Name": "Apple Inc.", "Sector": "Technology",
                    "Industry": "Consumer Electronics", "Assets_%": 8.0},
        "XOM.US": {"Code": "XOM", "Name": "Exxon Mobil", "Sector": "Energy",
                   "Industry": "Oil & Gas Integrated", "Assets_%": 1.5},
        "CASH": {"Code": "", "Name": "Cash", "Sector": "", "Industry": "", "Assets_%": 0.1},
    }
    seen = {}

    def get(url, params=None, timeout=None):
        seen.update(url=url, params=params)
        return _Resp(payload)

    h = EODHDAdapter("tok", http_get=get).fetch_etf_holdings("SPY")
    assert seen["url"].endswith("fundamentals/SPY.US")
    assert seen["params"]["filter"] == "ETF_Data::Holdings"
    assert list(h.columns) == ["ticker", "name", "sector", "industry", "weight"]
    assert list(h["ticker"]) == ["AAPL", "XOM"]                  # code-less rows dropped
    assert h["weight"].tolist() == [0.08, 0.015]                 # percent -> fraction
