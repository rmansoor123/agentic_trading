import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import eod
from barstore.store.barstore import BarStore

ET = ZoneInfo("America/New_York")


def _bars(rows):
    return pd.DataFrame([{"ticker": t, "date": d, "open": 1, "high": 1, "low": 1, "close": 1,
                          "volume": 1, "source": "eodhd", "ingested_at": "x"} for t, d in rows])


def _store(tmp_path, last="2026-12-15"):
    s = BarStore(str(tmp_path))
    s.write_bars(_bars([(t, d) for t in ("AAA", "BBB", "CCC", "DDD") for d in ("2026-12-14", last)]
                       + [("OLD", "2026-12-01")]))
    s.set_meta(universe_asof=last, history_range=f"2026-12-14..{last}", vendor="eodhd")
    s.mark_validated("t")
    return s


def _bulk(day, tickers):
    return pd.DataFrame([{"ticker": t, "date": day, "open": 1, "high": 1, "low": 1, "close": 1,
                          "volume": 1} for t in tickers])


def test_trading_date_is_the_new_york_date():
    # 5:30 PM Pacific on Dec 16 is already Dec 17 in UTC but still Dec 16 in New York
    assert eod.trading_date(datetime(2026, 12, 17, 1, 30, tzinfo=ZoneInfo("UTC"))) == "2026-12-16"


def test_expected_tickers_are_those_that_traded_on_the_last_stored_session(tmp_path):
    assert eod.expected_tickers(_store(tmp_path)) == {"AAA", "BBB", "CCC", "DDD"}


def test_readiness_needs_the_benchmark_and_coverage():
    exp = {"AAA", "BBB", "CCC", "DDD"}
    r = eod.readiness(_bulk("2026-12-16", ["AAA", "BBB", "CCC", "DDD", "SPY"]), "2026-12-16", exp)
    assert r["ready"] and r["coverage"] == 1.0 and r["benchmark"]
    assert not eod.readiness(_bulk("2026-12-16", ["AAA", "BBB", "CCC", "DDD"]),
                             "2026-12-16", exp)["ready"]                   # no SPY yet
    assert not eod.readiness(_bulk("2026-12-16", ["AAA", "SPY"]), "2026-12-16", exp)["ready"]
    # the vendor still serving the previous day is not today's data
    stale = eod.readiness(_bulk("2026-12-15", ["AAA", "BBB", "CCC", "DDD", "SPY"]),
                          "2026-12-16", exp)
    assert not stale["ready"] and stale["rows"] == 0


class Clock:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now = self.now + pd.Timedelta(seconds=s)


class PollAdapter:
    """Serves nothing for the first `delay` polls, then the full day."""
    def __init__(self, delay, tickers=("AAA", "BBB", "CCC", "DDD", "SPY")):
        self.delay, self.tickers, self.calls = delay, tickers, 0

    def fetch_eod_bulk(self, day, exchange="US"):
        self.calls += 1
        if self.calls <= self.delay:
            return _bulk(day, [])
        return _bulk(day, self.tickers)


def test_wait_polls_until_ready_and_logs_every_check(tmp_path):
    s = _store(tmp_path)
    clock = Clock(datetime(2026, 12, 16, 16, 15, tzinfo=ET))
    a = PollAdapter(delay=2)
    assert eod.wait(str(tmp_path), a, "2026-12-16", interval=600,
                    deadline=datetime(2026, 12, 16, 22, 0, tzinfo=ET),
                    now=clock, sleep=clock.sleep, store=s)
    assert a.calls == 3
    with open(os.path.join(str(tmp_path), "eod_arrival.jsonl")) as f:
        log = [json.loads(line) for line in f]
    assert [x["ready"] for x in log] == [False, False, True]
    assert log[-1]["checked_at"].startswith("2026-12-16T16:35")


def test_wait_gives_up_at_the_deadline(tmp_path):
    s = _store(tmp_path)
    clock = Clock(datetime(2026, 12, 16, 21, 45, tzinfo=ET))
    a = PollAdapter(delay=99)
    assert not eod.wait(str(tmp_path), a, "2026-12-16", interval=600,
                        deadline=datetime(2026, 12, 16, 22, 0, tzinfo=ET),
                        now=clock, sleep=clock.sleep, store=s)
    assert a.calls == 2                                  # 21:45, 21:55; 22:05 is past it


def test_wait_is_immediately_ready_when_the_day_is_already_stored(tmp_path):
    s = _store(tmp_path, last="2026-12-16")
    a = PollAdapter(delay=99)
    assert eod.wait(str(tmp_path), a, "2026-12-16", store=s)
    assert a.calls == 0


def test_done_marker_matches_the_latest_stored_session(tmp_path):
    s = _store(tmp_path)
    d = str(tmp_path)
    assert not eod.done(d, s)
    eod.mark_done(d, s)
    assert eod.done(d, s)
    with open(os.path.join(d, "eod_status.json")) as f:
        assert json.load(f)["session"] == "2026-12-15"
    s.write_bars(pd.concat([s._read_table("bars"), _bars([("AAA", "2026-12-16")])]))
    assert not eod.done(d, s)                            # a newer session is not done


def _script(name):
    with open(os.path.join(os.path.dirname(eod.__file__), name)) as f:
        return f.read()


def test_evening_run_waits_then_builds_then_marks_before_sentiment():
    sh = _script("run_eod.sh")
    assert sh.index("eod.py wait") < sh.index("update_daily.py \"$DAY\"") \
        < sh.index("source scripts/pipeline.sh") < sh.index("eod.py mark \"$DAY\"") \
        < sh.index("--sentiment-only")


def test_morning_run_refetches_and_skips_the_pipeline_after_a_complete_evening():
    sh = _script("run_nightly.sh")
    assert sh.index("update_daily.py --refetch-last") < sh.index("eod.py done") \
        < sh.index("source scripts/pipeline.sh")
    assert "precompute_leads.py" not in sh            # only via pipeline.sh


def test_pipeline_builds_leads_before_journaling_them():
    sh = _script("pipeline.sh")
    assert sh.index("precompute_metrics.py") < sh.index("precompute_leads.py") \
        < sh.index("precompute_lab_leads.py") < sh.index("update_ledger.py")
