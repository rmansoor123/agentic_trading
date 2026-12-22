import logging
import os

import pandas as pd

import update_events as ue
from barstore.events.tables import TABLES, EventStore
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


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
                            max_calls=100, per_call=10)
    assert [len(c[1]) for c in a.calls] == [10, 10]       # 100 calls = 20 tickers
    # never fetched since the backfill: from the 120-day floor
    assert a.calls[0][2:] == ("2026-08-06", "2026-12-04")
    assert n == 20


def test_nightly_runs_update_events_after_the_daily_update():
    here = os.path.dirname(ue.__file__)
    with open(os.path.join(here, "run_nightly.sh")) as f:
        sh = f.read()
    assert "scripts/update_events.py" in sh
    assert sh.index("update_daily.py") < sh.index("update_events.py") \
        < sh.index("source scripts/pipeline.sh")
    with open(os.path.join(here, "run_eod.sh")) as f:
        eod = f.read()
    # evening: earnings + insider before the leads, sentiment after them
    assert eod.index("update_daily.py") < eod.index("--no-sentiment") \
        < eod.index("source scripts/pipeline.sh") < eod.index("--sentiment-only")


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
                               max_calls=100, per_call=10)
    # 100 calls = 20 tickers; batch 0 (10 tickers) succeeds, batch 1 fails
    assert n == 10
    assert "batch 1 fetch failed" in caplog.text


def _insider_days(a):
    return [c[2] for c in a.calls if c[0] == "insider"]


def test_insider_default_window_is_35_days(tmp_path):
    a = FakeAdapter()
    ue.update_insider(EventStore(str(tmp_path)), a, "2026-12-04")
    assert _insider_days(a)[0] == "2026-10-30"           # 35 days back
    assert _insider_days(a)[-1] == "2026-12-04"


def test_insider_catches_up_from_the_last_fetched_date(tmp_path):
    es = EventStore(str(tmp_path))
    es.set_fetched_through("insider", "2026-11-14")       # 20 days ago
    a = FakeAdapter()
    ue.update_insider(es, a, "2026-12-04")
    # from 2026-11-14 - 35 days = 2026-10-10 (Sat) -> first weekday 10-12
    assert _insider_days(a)[0] == "2026-10-12"
    assert es.fetched_through("insider") == "2026-12-04"


def test_a_failed_insider_request_does_not_advance_fetched_through(tmp_path):
    es = EventStore(str(tmp_path))
    es.set_fetched_through("insider", "2026-11-14")
    a = FakeAdapter(raise_on_day="2026-11-30")
    ue.update_insider(es, a, "2026-12-04")
    assert es.fetched_through("insider") == "2026-11-14"


def test_catch_up_is_floored_at_120_days_with_a_warning(tmp_path, caplog):
    es = EventStore(str(tmp_path))
    es.set_fetched_through("insider", "2026-06-01")
    es.set_fetched_through("earnings", "2026-06-01")
    a = FakeAdapter()
    with caplog.at_level(logging.WARNING):
        ue.update_insider(es, a, "2026-12-04")
        ue.update_earnings(es, a, "2026-12-04")
    assert _insider_days(a)[0] == "2026-08-06"            # 2026-12-04 - 120 days (Thu)
    assert [c for c in a.calls if c[0] == "earnings"] == [("earnings", "2026-08-06",
                                                           "2026-12-04")]
    assert "run backfill_events.py" in caplog.text


def test_earnings_catches_up_and_records_the_fetch(tmp_path):
    es = EventStore(str(tmp_path))
    es.set_fetched_through("earnings", "2026-11-14")
    a = FakeAdapter()
    ue.update_earnings(es, a, "2026-12-04")
    assert a.calls == [("earnings", "2026-10-24", "2026-12-04")]   # 11-14 - 21 days
    assert es.fetched_through("earnings") == "2026-12-04"


def test_sentiment_orders_by_last_fetch_and_starts_each_batch_there(tmp_path):
    es = EventStore(str(tmp_path))
    es.set_sentiment_fetched(["A"], "2026-12-03")
    es.set_sentiment_fetched(["B"], "2026-11-20")
    es.set_sentiment_fetched(["C"], "2026-11-25")
    a = FakeAdapter()
    ue.update_sentiment(es, a, ["A", "B", "C", "D"], "2026-12-04", max_calls=15, per_call=2)
    calls = [c for c in a.calls if c[0] == "sentiment"]
    # D never fetched since the backfill, then B (11-20), C (11-25); A is capped out
    assert [c[1] for c in calls] == [("D", "B"), ("C",)]
    assert calls[0][2] == "2026-08-06"                    # D: the 120-day floor
    assert calls[1][2] == "2026-11-22"                    # C: 11-25 - 3 days
    got = es.sentiment_fetched()
    assert got["B"] == got["C"] == got["D"] == "2026-12-04" and got["A"] == "2026-12-03"


def test_a_failed_sentiment_batch_keeps_its_fetch_date(tmp_path):
    es = EventStore(str(tmp_path))
    es.set_sentiment_fetched(["A", "B"], "2026-11-20")
    a = FakeAdapter(raise_on_batch=0)
    ue.update_sentiment(es, a, ["A", "B"], "2026-12-04", max_calls=100, per_call=10)
    assert es.sentiment_fetched() == {"A": "2026-11-20", "B": "2026-11-20"}


def test_nightly_sentiment_refreshes_covered_tickers_still_trading(tmp_path, monkeypatch):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=3, years=1)
    end = BarStore(d)._read_table("bars")["date"].max()
    es = EventStore(d)
    es.mark_covered("sentiment", [*DEMO_TICKERS[:4], "GONE"])   # GONE has no bars
    # nothing passes today's liquidity gate: covered names that still trade are refreshed
    monkeypatch.setattr(BarStore, "universe", lambda self, *a, **k: [])
    a = FakeAdapter()
    ue.run(d, a, end)
    fetched = {t for c in a.calls if c[0] == "sentiment" for t in c[1]}
    assert fetched == set(DEMO_TICKERS[:4])


def test_sentiment_stops_at_its_time_limit_and_keeps_what_it_fetched(tmp_path):
    a = FakeAdapter()
    es = EventStore(str(tmp_path))
    clock = iter([0.0, 0.0, 50.0, 200.0, 300.0])           # start, batch 1, 2, 3 (past limit)
    n = ue.update_sentiment(es, a, [f"T{i}" for i in range(40)], "2026-12-04",
                            max_calls=1000, per_call=10, max_seconds=100,
                            clock=lambda: next(clock))
    assert len([c for c in a.calls if c[0] == "sentiment"]) == 2
    assert n == 20
    assert set(es.sentiment_fetched()) == set(sorted(f"T{i}" for i in range(40))[:20])


def test_run_can_skip_or_isolate_sentiment(tmp_path):
    d = str(tmp_path)
    generate_demo_store(d, seed=1, years=1)
    es = EventStore(d)
    es.mark_covered("sentiment", DEMO_TICKERS)
    end = BarStore(d).store_meta()["history_range"].split("..")[1]
    a = FakeAdapter()
    out = ue.run(d, a, end, sentiment=False)
    assert set(out) == {"earnings", "insider", "upcoming"}
    assert not [c for c in a.calls if c[0] == "sentiment"]
    b = FakeAdapter()
    out = ue.run(d, b, end, earnings_insider=False)
    assert set(out) == {"sentiment"}
    assert {c[0] for c in b.calls} == {"sentiment"}


def test_upcoming_keeps_only_future_unreported_dates_and_replaces_the_file(tmp_path):
    class Cal:
        def fetch_earnings_calendar(self, start, end):
            self.window = (start, end)
            return pd.DataFrame([["AAA", "2026-12-10", "2026-12-31", "after", None, 1.0],
                                 ["AAA", "2027-01-20", "2026-12-31", "after", None, 1.0],
                                 ["BBB", "2026-12-05", "2026-09-30", "before", 1.0, 1.0]],
                                columns=TABLES["earnings"][0])
    a = Cal()
    assert ue.update_upcoming(str(tmp_path), a, "2026-12-04") == 1
    assert a.window == ("2026-12-05", "2027-03-04")
    up = pd.read_parquet(tmp_path / ue.UPCOMING_FILE)
    assert up[["ticker", "report_date"]].values.tolist() == [["AAA", "2026-12-10"]]
