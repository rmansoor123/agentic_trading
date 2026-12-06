import logging
import os

import pandas as pd

import update_events as ue
from barstore.events.tables import TABLES, EventStore


class FakeAdapter:
    def __init__(self, insider_n=3, raise_on_day=None, raise_on_batch=None):
        self.calls = []
        self.insider_n = insider_n
        self.raise_on_day = raise_on_day  # day to raise on for insider
        self.raise_on_batch = raise_on_batch  # batch index to raise on for sentiment

    def fetch_earnings_calendar(self, start, end):
        self.calls.append(("earnings", start, end))
        return pd.DataFrame([["AAA", end, end, "after", 1.0, 0.9]],
                            columns=TABLES["earnings"][0])

    def fetch_insider(self, start, end, ticker=None, limit=1000):
        self.calls.append(("insider", ticker, start, end))
        if start == self.raise_on_day:
            raise ValueError(f"Test error on day {start}")
        return pd.DataFrame([["AAA", start, start, str(i), "x", "Officer", "P", float(i), 1.0]
                             for i in range(self.insider_n)], columns=TABLES["insider"][0])

    def fetch_sentiment(self, tickers, start, end):
        batch_idx = len([c for c in self.calls if c[0] == "sentiment"])
        self.calls.append(("sentiment", tuple(tickers), start, end))
        if batch_idx == self.raise_on_batch:
            raise ValueError(f"Test error on batch {batch_idx}")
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


def test_insider_continues_on_failed_day(tmp_path, caplog):
    """When one day's fetch fails, other days' rows are still stored."""
    a = FakeAdapter(raise_on_day="2026-11-30")
    with caplog.at_level(logging.WARNING):
        n = ue.update_insider(EventStore(str(tmp_path)), a, "2026-12-04", days=7)
    # 6 business days, but one fails; 5 succeed with 3 rows each = 15 rows
    assert n == 5 * 3
    assert "2026-11-30 fetch failed" in caplog.text


def test_sentiment_continues_on_failed_batch(tmp_path, caplog):
    """When one batch's fetch fails, other batches' rows are still stored."""
    a = FakeAdapter(raise_on_batch=1)
    tickers = [f"T{i}" for i in range(25)]
    with caplog.at_level(logging.WARNING):
        n = ue.update_sentiment(EventStore(str(tmp_path)), a, tickers, "2026-12-04",
                               days=10, max_calls=100, per_call=10)
    # 100 calls = 20 tickers; batch 0 (10 tickers) succeeds, batch 1 fails
    assert n == 10
    assert "batch 1 fetch failed" in caplog.text


def test_sentiment_prioritizes_stalest_tickers(tmp_path, caplog):
    """Sentiment ordering prioritizes stalest tickers first."""
    es = EventStore(str(tmp_path))

    # Pre-populate sentiment table: A fresh (2026-12-04), B stale (2026-12-01)
    df = pd.DataFrame([
        ["A", "2026-12-04", 1, 0.5],
        ["B", "2026-12-01", 1, 0.5]
    ], columns=TABLES["sentiment"][0])
    es.upsert("sentiment", df)

    # Cap allows only 1 ticker; should fetch B (stalest) not A (freshest)
    a = FakeAdapter()
    with caplog.at_level(logging.INFO):
        ue.update_sentiment(es, a, ["A", "B"], "2026-12-04",
                           days=10, max_calls=5, per_call=10)

    # Only B should be fetched
    assert [c[1] for c in a.calls if c[0] == "sentiment"] == [("B",)]
    assert "sentiment cap: refreshing 1 of 2 tickers" in caplog.text
