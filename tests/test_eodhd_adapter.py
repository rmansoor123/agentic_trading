from barstore.adapters.eodhd import EODHDAdapter


class FakeResp:
    def __init__(self, payload):
        self._payload = payload
    def raise_for_status(self):
        pass
    def json(self):
        return self._payload


def make_get(routes):
    def _get(url, params=None, timeout=None):
        for key, payload in routes.items():
            if key in url:
                return FakeResp(payload)
        raise AssertionError(f"unexpected url {url}")
    return _get


def test_fetch_eod_maps_raw_columns():
    routes = {"/eod/AAPL.US": [
        {"date": "2020-01-02", "open": 10.0, "high": 11.0, "low": 9.0,
         "close": 10.5, "adjusted_close": 10.5, "volume": 1000}]}
    a = EODHDAdapter("tok", http_get=make_get(routes))
    df = a.fetch_eod("AAPL", "2020-01-01", "2020-12-31")
    assert list(df.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert df.iloc[0]["close"] == 10.5  # RAW close, not adjusted_close


def test_fetch_corporate_actions_merges_splits_and_dividends():
    routes = {
        "/div/AAPL.US": [{"date": "2020-02-07", "value": 0.77}],
        "/splits/AAPL.US": [{"date": "2020-08-31", "split": "4/1"}],
    }
    a = EODHDAdapter("tok", http_get=make_get(routes))
    ca = a.fetch_corporate_actions("AAPL").set_index("ex_date")
    assert ca.loc["2020-02-07", "type"] == "dividend"
    assert ca.loc["2020-02-07", "value"] == 0.77
    assert ca.loc["2020-08-31", "type"] == "split"
    assert ca.loc["2020-08-31", "value"] == 4.0  # "4/1" -> 4.0


def test_fetch_metadata_pulls_sector_industry():
    routes = {"/fundamentals/AAPL.US": {
        "General": {"Name": "Apple Inc", "Exchange": "NASDAQ", "Type": "Common Stock",
                    "Sector": "Technology", "Industry": "Consumer Electronics"}}}
    a = EODHDAdapter("tok", http_get=make_get(routes))
    m = a.fetch_metadata("AAPL")
    assert m["sector"] == "Technology"
    assert m["type"] == "common"


def test_fetch_snapshot_returns_price_per_symbol():
    routes = {"/real-time/AAPL.US": {"code": "AAPL.US", "close": 187.4}}
    a = EODHDAdapter("tok", http_get=make_get(routes))
    assert a.fetch_snapshot(["AAPL"]) == {"AAPL": 187.4}


def _stub_fundamentals(url, params=None, timeout=None):
    return FakeResp({
        "General": {
            "Name": "Apple Inc", "Exchange": "NASDAQ",
            "Type": "Common Stock", "Sector": "Technology",
            "Industry": "Consumer Electronics",
        },
        "Highlights": {
            "MarketCapitalization": 2_800_000_000_000.0,
        },
        "SharesStats": {
            "SharesOutstanding": 24_600_000_000.0,
        },
    })


def test_fetch_metadata_includes_market_cap():
    adapter = EODHDAdapter("tok", http_get=_stub_fundamentals)
    m = adapter.fetch_metadata("AAPL")
    assert m["market_cap"] == 2_800_000_000_000.0
    assert m["shares_outstanding"] == 24_600_000_000.0


def test_fetch_metadata_degraded_path_has_zero_fundamentals():
    """On 403/404 degrade, market_cap and shares_outstanding must be 0.0."""
    import requests

    class FakeHTTPError(requests.exceptions.HTTPError):
        def __init__(self, status):
            super().__init__()
            self.response = type("R", (), {"status_code": status})()

    def _failing_get(url, params=None, timeout=None):
        raise FakeHTTPError(403)

    adapter = EODHDAdapter("tok", http_get=_failing_get)
    m = adapter.fetch_metadata("AAPL")
    assert m["market_cap"] == 0.0
    assert m["shares_outstanding"] == 0.0
