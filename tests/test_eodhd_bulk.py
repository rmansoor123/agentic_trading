"""Bulk EOD endpoint: one call returns a whole exchange for a day."""
from barstore.adapters.eodhd import EODHDAdapter


class _Resp:
    def __init__(self, payload):
        self._p = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._p


def test_fetch_eod_bulk_maps_and_trims_columns():
    payload = [
        {"code": "AAPL", "exchange_short_name": "US", "date": "2026-08-13",
         "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "adjusted_close": 1.5, "volume": 100},
        {"code": "SPY", "exchange_short_name": "US", "date": "2026-08-13",
         "open": 10, "high": 11, "low": 9, "close": 10.5, "adjusted_close": 10.5, "volume": 200},
    ]
    a = EODHDAdapter("tok", http_get=lambda *ar, **k: _Resp(payload))
    df = a.fetch_eod_bulk("2026-08-13")
    assert list(df.columns) == ["ticker", "date", "open", "high", "low", "close", "volume"]
    assert set(df["ticker"]) == {"AAPL", "SPY"}
    assert "adjusted_close" not in df.columns   # we store RAW close


def test_fetch_eod_bulk_empty_on_non_trading_day():
    a = EODHDAdapter("tok", http_get=lambda *ar, **k: _Resp([]))
    df = a.fetch_eod_bulk("2026-08-15")
    assert df.empty
    assert list(df.columns) == ["ticker", "date", "open", "high", "low", "close", "volume"]


def test_fetch_actions_bulk_returns_splits_and_dividends_in_store_shape():
    payloads = {
        "splits": [{"code": "SNDK", "exchange": "US", "date": "2026-11-20", "split": "8.000000/1.000000"},
                   {"code": "TINY", "exchange": "US", "date": "2026-11-20", "split": "1.000000/20.000000"}],
        "dividends": [{"code": "AEP", "exchange": "US", "date": "2026-11-20", "dividend": "0.97000",
                       "unadjustedValue": "0.9700000000"}],
    }
    calls = []

    class R:
        def __init__(self, p):
            self.p = p

        def raise_for_status(self):
            pass

        def json(self):
            return self.p

    def get(url, params=None, timeout=None):
        calls.append((url, dict(params)))
        return R(payloads[params["type"]])

    df = EODHDAdapter("tok", http_get=get).fetch_actions_bulk("2026-11-20")
    assert all(u.endswith("eod-bulk-last-day/US") and p["date"] == "2026-11-20" for u, p in calls)
    assert list(df.columns) == ["ticker", "ex_date", "type", "value"]
    rows = {(r.ticker, r.type): r.value for r in df.itertuples()}
    assert rows == {("SNDK", "split"): 8.0, ("TINY", "split"): 0.05, ("AEP", "dividend"): 0.97}


def test_fetch_actions_bulk_empty_day():
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return []

    df = EODHDAdapter("tok", http_get=lambda *a, **k: R()).fetch_actions_bulk("2026-11-21")
    assert df.empty and list(df.columns) == ["ticker", "ex_date", "type", "value"]
