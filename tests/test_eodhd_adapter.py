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
