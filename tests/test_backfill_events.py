import pytest
import pandas as pd

import backfill_events as bf
from barstore.events.tables import TABLES, EventStore
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


class FakeAdapter:
    def __init__(self, limit=100_000, insider_rows=None):
        self.used, self.limit, self.calls = 0, limit, []
        self.insider_rows = insider_rows or (lambda t, s, e: 3)

    def api_usage(self):
        return self.used, self.limit

    def fetch_earnings_calendar(self, start, end):
        self.used += 1
        self.calls.append(("earnings", start, end))
        return pd.DataFrame([["AAA", start, start, "before", 1.0, 0.9]],
                            columns=TABLES["earnings"][0])

    def fetch_insider(self, start, end, ticker=None, limit=1000):
        self.used += 10
        self.calls.append(("insider", ticker, start, end))
        n = self.insider_rows(ticker, start, end)
        return pd.DataFrame([[ticker, start, start, str(i), "x", "Officer", "P", float(i), 1.0]
                             for i in range(n)], columns=TABLES["insider"][0])

    def fetch_sentiment(self, tickers, start, end):
        self.used += 5 * len(tickers)
        self.calls.append(("sentiment", tuple(tickers), start, end))
        return pd.DataFrame([[t, start, 1, 0.1] for t in tickers[:1]],
                            columns=TABLES["sentiment"][0])


def test_budget_stops_before_the_reserve():
    a = FakeAdapter(limit=1000)
    a.used = 950
    b = bf.Budget(a, reserve=30)
    assert b.spend(10) and b.spend(10)
    assert not b.spend(1)


def test_earnings_backfill_requests_one_year_at_a_time(tmp_path):
    es, a = EventStore(str(tmp_path)), FakeAdapter()
    assert bf.backfill_earnings(es, a, bf.Budget(a, 0), "2010-01-01", "2012-03-31")
    assert [c[1:] for c in a.calls] == [("2010-01-01", "2010-12-31"),
                                        ("2011-01-01", "2011-12-31"),
                                        ("2012-01-01", "2012-03-31")]
    assert len(es.read("earnings")) == 3


def test_insider_splits_truncated_windows(tmp_path):
    es = EventStore(str(tmp_path))
    span = lambda s, e: (pd.Timestamp(e) - pd.Timestamp(s)).days
    a = FakeAdapter(insider_rows=lambda t, s, e: 1000 if span(s, e) > 3000 else 5)
    assert bf.backfill_insider(es, a, bf.Budget(a, 0), ["AAA"], "2010-01-01", "2026-12-04")
    assert len(a.calls) == 7                     # 1 full + 2 halves + 4 quarters
    assert len(es.read("insider")) == 20         # only the 4 untruncated windows kept
    assert es.covered("insider") == {"AAA"}


def test_insider_resumes_after_the_budget_runs_out(tmp_path):
    es = EventStore(str(tmp_path))
    a = FakeAdapter(limit=25)                    # room for two 10-call requests
    assert not bf.backfill_insider(es, a, bf.Budget(a, 0), ["A", "B", "C"],
                                   "2020-01-01", "2020-12-31")
    assert es.covered("insider") == {"A", "B"}
    a.limit = 1000
    assert bf.backfill_insider(es, a, bf.Budget(a, 0), ["A", "B", "C"],
                               "2020-01-01", "2020-12-31")
    assert [c[1] for c in a.calls] == ["A", "B", "C"]
    assert es.covered("insider") == {"A", "B", "C"}


def test_sentiment_batches_and_covers_tickers_without_news(tmp_path):
    es, a = EventStore(str(tmp_path)), FakeAdapter()
    tickers = [f"T{i}" for i in range(12)]
    assert bf.backfill_sentiment(es, a, bf.Budget(a, 0), tickers, "2020-06-01", "2026-12-04",
                                 per_call=10)
    assert [len(c[1]) for c in a.calls] == [10, 2]
    assert es.covered("sentiment") == set(tickers)
    assert len(es.read("sentiment")) == 2


def test_target_tickers_are_common_stocks_ordered_by_dollar_volume(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=5, years=2)
    store = BarStore(d)
    out = bf.target_tickers(store, since="2000-01-01")
    assert out and set(out) <= set(DEMO_TICKERS)
    bars = store._read_table("bars")
    recent = bars.sort_values("date").groupby("ticker").tail(20)
    dv = (recent["close"] * recent["volume"]).groupby(recent["ticker"]).mean()
    assert out == dv.loc[out].sort_values(ascending=False).index.tolist()


def test_insider_marks_truncated_tickers_separately(tmp_path):
    es = EventStore(str(tmp_path))
    # Always return 1000 rows (truncated) for a 20-day window
    a = FakeAdapter(insider_rows=lambda t, s, e: 1000)
    # This should trigger the 31-day limit and mark as truncated
    assert bf.backfill_insider(es, a, bf.Budget(a, 0), ["AAA"], "2020-01-01", "2020-01-20")
    assert es.covered("insider") == {"AAA"}
    assert es.covered("insider_truncated") == {"AAA"}
    assert len(es.read("insider")) > 0


def test_insider_flushes_on_exception(tmp_path):
    es = EventStore(str(tmp_path))
    call_count = [0]

    def counting_insider(start, end, ticker=None, limit=1000):
        call_count[0] += 1
        if call_count[0] == 3:  # Raise on 3rd call
            raise ValueError("API error")
        return pd.DataFrame([[ticker, start, start, str(i), "x", "Officer", "P", float(i), 1.0]
                             for i in range(5)], columns=TABLES["insider"][0])

    a = FakeAdapter()
    a.fetch_insider = counting_insider

    with pytest.raises(ValueError, match="API error"):
        bf.backfill_insider(es, a, bf.Budget(a, 0), ["A", "B", "C"], "2020-01-01", "2020-12-31")

    # First 2 tickers should be marked covered
    assert es.covered("insider") == {"A", "B"}
    assert len(es.read("insider")) > 0


def test_sentiment_flushes_on_exception(tmp_path):
    es = EventStore(str(tmp_path))
    call_count = [0]

    def counting_sentiment(tickers, start, end):
        call_count[0] += 1
        if call_count[0] == 3:  # Raise on 3rd call
            raise ValueError("API error")
        return pd.DataFrame([[t, start, 1, 0.1] for t in tickers[:1]],
                            columns=TABLES["sentiment"][0])

    a = FakeAdapter()
    a.fetch_sentiment = counting_sentiment

    tickers = [f"T{i}" for i in range(30)]
    with pytest.raises(ValueError, match="API error"):
        bf.backfill_sentiment(es, a, bf.Budget(a, 0), tickers, "2020-06-01", "2026-12-04", per_call=10)

    # First 20 tickers should be marked covered (2 batches of 10)
    assert es.covered("sentiment") == set([f"T{i}" for i in range(20)])
    assert len(es.read("sentiment")) > 0


class _UsageCounter:
    def __init__(self):
        self.reads = 0

    def api_usage(self):
        self.reads += 1
        return 0, 1_000_000


def test_budget_rechecks_usage_by_calls_spent_not_requests():
    a = _UsageCounter()
    b = bf.Budget(a, reserve=0)
    for _ in range(150):                 # 150 one-call requests: under 1,000 calls
        assert b.spend(1)
    assert a.reads == 1
    a2 = _UsageCounter()
    b2 = bf.Budget(a2, reserve=0, recheck_calls=1000)
    for _ in range(100):                 # 100 ten-call requests = 1,000 calls
        assert b2.spend(10)
    assert a2.reads == 1
    assert b2.spend(10)                  # the next request re-reads the account's usage
    assert a2.reads == 2


def test_run_marks_only_finished_tables_complete(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=5, years=2)
    a = FakeAdapter(limit=100)                  # earnings fits; insider runs out of budget
    status = bf.run(d, a, "2026-12-04", reserve=0, only=("earnings", "insider"))
    assert status == {"earnings": True, "insider": False}
    assert EventStore(d).complete() == {"earnings"}
    a.limit = 1_000_000
    assert bf.run(d, a, "2026-12-04", reserve=0, only=("insider",)) == {"insider": True}
    assert EventStore(d).complete() == {"earnings", "insider"}


def test_target_tickers_can_require_a_minimum_market_cap(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=5, years=2)
    store = BarStore(d)
    secs = store._read_table("securities").copy()
    big = sorted(secs["ticker"])[:2]
    secs["market_cap"] = [2e10 if t in big else 5e9 for t in secs["ticker"]]
    store.write_securities(secs)
    store = BarStore(d)
    assert set(bf.target_tickers(store, since="2000-01-01", min_market_cap=1e10)) == set(big)
    assert len(bf.target_tickers(store, since="2000-01-01")) == len(DEMO_TICKERS)


def test_weekly_backfill_covers_every_company():
    import os
    with open(os.path.join(os.path.dirname(bf.__file__), "run_weekly.sh")) as f:
        weekly = f.read()
    assert "backfill_events.py --reserve 30000 >>" in weekly
    assert "--min-market-cap" not in weekly


def test_main_exit_code_says_whether_the_backfill_is_complete(monkeypatch, tmp_path):
    monkeypatch.setenv("EODHD_API_TOKEN", "tok")
    monkeypatch.setenv("BARSTORE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(bf.sys, "argv", ["backfill_events.py"])
    monkeypatch.setattr(bf, "run", lambda *a, **k: {"earnings": True, "insider": False})
    assert bf.main() == 3
    monkeypatch.setattr(bf, "run", lambda *a, **k: {"earnings": True, "insider": True})
    assert bf.main() == 0


def test_nightly_expands_the_backfill_once_then_reruns_the_lab():
    import os
    with open(os.path.join(os.path.dirname(bf.__file__), "run_nightly.sh")) as f:
        sh = f.read()
    step = sh[sh.index("expand_event_backfill.flag ]"):]
    assert "backfill_events.py --reserve 5000 >>" in step
    assert step.index("backfill_events.py") < step.index("rm -f data/expand_event_backfill.flag") \
        < step.index("run_signal_lab.py --years 13")
    assert "--min-market-cap" not in step
