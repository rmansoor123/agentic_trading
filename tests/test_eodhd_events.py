"""Event endpoints: earnings calendar, insider filings, news sentiment, API usage."""
import math

from barstore.adapters.eodhd import EODHDAdapter


class _R:
    def __init__(self, p):
        self.p = p

    def raise_for_status(self):
        pass

    def json(self):
        return self.p


def _adapter(payload, calls):
    def get(url, params=None, timeout=None):
        calls.append((url, dict(params)))
        return _R(payload)
    return EODHDAdapter("tok", http_get=get)


def test_earnings_calendar_keeps_us_rows_and_maps_timing():
    payload = {"earnings": [
        {"code": "AAPL.US", "report_date": "2026-11-02", "date": "2026-09-30",
         "before_after_market": "AfterMarket", "actual": 2.05, "estimate": 1.98},
        {"code": "JPM.US", "report_date": "2026-10-14", "date": "2026-09-30",
         "before_after_market": "BeforeMarket", "actual": 5.1, "estimate": None},
        {"code": "XYZ.US", "report_date": "2026-10-15", "date": "2026-09-30",
         "before_after_market": None, "actual": None, "estimate": 0.2},
        {"code": "2388.TW", "report_date": "2026-10-15", "date": "2026-09-30",
         "before_after_market": None, "actual": 1.0, "estimate": 1.0}]}
    calls = []
    df = _adapter(payload, calls).fetch_earnings_calendar("2026-10-01", "2026-11-30")
    assert list(df.columns) == ["ticker", "report_date", "period_end", "timing",
                                "actual", "estimate"]
    assert df["ticker"].tolist() == ["AAPL", "JPM", "XYZ"]
    assert df["timing"].tolist() == ["after", "before", None]
    assert df["estimate"].isna().tolist() == [False, True, False]
    assert math.isnan(df["actual"].iloc[2])
    url, params = calls[0]
    assert url.endswith("/calendar/earnings")
    assert params["from"] == "2026-10-01" and params["to"] == "2026-11-30"


def test_earnings_calendar_empty_response():
    df = _adapter({"earnings": []}, []).fetch_earnings_calendar("2026-10-01", "2026-10-02")
    assert df.empty and "timing" in df.columns


def test_insider_maps_fields_and_passes_ticker():
    payload = [
        {"code": "AAPL", "exchange": "US", "date": "2026-12-01", "reportDate": "2026-12-03",
         "ownerCik": "0001780525", "ownerName": "Newstead Jennifer",
         "ownerRelationship": "Officer", "transactionDate": "2026-12-01",
         "transactionCode": "S", "transactionAmount": 2398, "transactionPrice": 350.93},
        {"code": "AAPL", "exchange": "US", "date": "2026-11-27", "reportDate": "2026-11-30",
         "ownerCik": None, "ownerName": "Khan Sabih", "ownerRelationship": "Officer",
         "transactionDate": "2026-11-27", "transactionCode": "P",
         "transactionAmount": 100, "transactionPrice": None}]
    calls = []
    df = _adapter(payload, calls).fetch_insider("2026-11-01", "2026-12-05", ticker="AAPL")
    assert list(df.columns) == ["ticker", "txn_date", "filing_date", "owner_cik",
                                "owner_name", "relationship", "code", "shares", "price"]
    assert df["filing_date"].tolist() == ["2026-12-03", "2026-11-30"]
    assert df["txn_date"].tolist() == ["2026-12-01", "2026-11-27"]
    assert df["code"].tolist() == ["S", "P"]
    assert df["owner_cik"].tolist() == ["0001780525", ""]
    assert df["shares"].tolist() == [2398.0, 100.0]
    assert math.isnan(df["price"].iloc[1])
    params = calls[0][1]
    assert calls[0][0].endswith("/insider-transactions")
    assert params["code"] == "AAPL.US" and params["limit"] == 1000
    assert params["from"] == "2026-11-01" and params["to"] == "2026-12-05"


def test_insider_market_wide_sends_no_code():
    calls = []
    df = _adapter([], calls).fetch_insider("2026-12-01", "2026-12-01")
    assert df.empty and "filing_date" in df.columns
    assert "code" not in calls[0][1]


def test_sentiment_flattens_per_ticker_lists():
    payload = {"AAPL.US": [{"date": "2026-12-04", "count": 3, "normalized": 0.4},
                           {"date": "2026-12-05", "count": 1, "normalized": -0.2}],
               "MSFT.US": []}
    calls = []
    df = _adapter(payload, calls).fetch_sentiment(["AAPL", "MSFT"], "2026-12-01", "2026-12-05")
    assert list(df.columns) == ["ticker", "date", "count", "tone"]
    assert df["ticker"].tolist() == ["AAPL", "AAPL"]
    assert df["count"].tolist() == [3, 1]
    assert df["tone"].tolist() == [0.4, -0.2]
    assert calls[0][1]["s"] == "AAPL.US,MSFT.US"
    assert calls[0][0].endswith("/sentiments")


def test_api_usage():
    a = _adapter({"apiRequests": 74330, "dailyRateLimit": 100000}, [])
    assert a.api_usage() == (74330, 100000)


def test_yesterdays_counter_is_not_todays():
    from barstore.intraday.budget import used_today
    j = {"apiRequests": 96074, "apiRequestsDate": "2026-12-26"}
    assert used_today(j, "2026-12-27") == 0 and used_today(j, "2026-12-26") == 96074
    assert _adapter({**j, "dailyRateLimit": 100000}, []).api_usage()[1] == 100000
