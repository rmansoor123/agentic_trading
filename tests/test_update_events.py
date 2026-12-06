import logging
import os

import pandas as pd

import update_events as ue
from barstore.events.tables import TABLES, EventStore


class FakeAdapter:
    def __init__(self, insider_n=3):
        self.calls, self.insider_n = [], insider_n

    def fetch_earnings_calendar(self, start, end):
        self.calls.append(("earnings", start, end))
        return pd.DataFrame([["AAA", end, end, "after", 1.0, 0.9]],
                            columns=TABLES["earnings"][0])

    def fetch_insider(self, start, end, ticker=None, limit=1000):
        self.calls.append(("insider", ticker, start, end))
        return pd.DataFrame([["AAA", start, start, str(i), "x", "Officer", "P", float(i), 1.0]
                             for i in range(self.insider_n)], columns=TABLES["insider"][0])

    def fetch_sentiment(self, tickers, start, end):
        self.calls.append(("sentiment", tuple(tickers), start, end))
        return pd.DataFrame([[t, end, 2, 0.3] for t in tickers], columns=TABLES["sentiment"][0])


def test_earnings_reads_a_trailing_window(tmp_path):
    a = FakeAdapter()
    assert ue.update_earnings(EventStore(str(tmp_path)), a, "2026-12-04", days=21) == 1
    assert a.calls == [("earnings", "2026-11-13", "2026-12-04")]


def test_insider_is_market_wide_per_weekday(tmp_path):
    a = FakeAdapter()
    n = ue.update_insider(EventStore(str(tmp_path)), a, "2026-12-04", days=7)
    days = [c[2] for c in a.calls]
    assert days == ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
                    "2026-12-04"]
    assert all(c[1] is None and c[2] == c[3] for c in a.calls)
    assert n == 6 * 3


def test_insider_warns_when_a_day_is_truncated(tmp_path, caplog):
    a = FakeAdapter(insider_n=1000)
    with caplog.at_level(logging.WARNING):
        ue.update_insider(EventStore(str(tmp_path)), a, "2026-12-04", days=0)
    assert "truncated" in caplog.text


def test_sentiment_caps_calls_and_batches(tmp_path):
    a = FakeAdapter()
    tickers = [f"T{i}" for i in range(25)]
    n = ue.update_sentiment(EventStore(str(tmp_path)), a, tickers, "2026-12-04",
                            days=10, max_calls=100, per_call=10)
    assert [len(c[1]) for c in a.calls] == [10, 10]       # 100 calls = 20 tickers
    assert a.calls[0][2:] == ("2026-11-24", "2026-12-04")
    assert n == 20


def test_nightly_runs_update_events_after_the_daily_update():
    sh = open(os.path.join(os.path.dirname(ue.__file__), "run_nightly.sh")).read()
    assert "scripts/update_events.py" in sh
    assert sh.index("update_daily.py") < sh.index("update_events.py") \
        < sh.index("precompute_leads.py")
