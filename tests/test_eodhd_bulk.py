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
