import datetime as dt
import json
import os
import time

import pandas as pd
import precompute_briefing as pb
import pytest
from barstore import briefing as B
from barstore.schwab import client as S


def test_schwab_days_reads_the_stored_login_only(tmp_path):
    assert pb.schwab_days(str(tmp_path)) is None
    S.TokenStore(str(tmp_path)).save({"access_token": "x", "refresh_token": "y",
                                      "refresh_expires_at": time.time() + 2.5 * 86400})
    assert pb.schwab_days(str(tmp_path)) == 2.5


# --- failure handling: retry until the open, never replace a good briefing with an empty one

def _at(h, m, day=23):
    return dt.datetime(2026, 12, day, h, m, tzinfo=B.ET)


class FakeAdapter:
    """quotes / events: one entry per attempt (the last repeats) — True answers, False raises."""

    def __init__(self, quotes=(True,), events=(True,), price=11.0):
        self.quotes, self.events, self.price = list(quotes), list(events), price
        self.calls = 0

    @staticmethod
    def _next(seq):
        return seq.pop(0) if len(seq) > 1 else seq[0]

    def fetch_extended_quotes(self, tickers):
        self.calls += 1
        if not self._next(self.quotes):
            raise ConnectionError("url: /api/x?api_token=SECRET")
        return pd.DataFrame({"ticker": tickers, "last": self.price, "eth_price": float("nan"),
                             "eth_time": float("nan")})

    def fetch_economic_events(self, start, end):
        if not self._next(self.events):
            raise ConnectionError("url: /api/x?api_token=SECRET")
        return pd.DataFrame([{"date": f"{start} 15:00:00", "event": "GDP", "importance": "high",
                              "actual": None, "estimate": 1.0, "previous": 1.0, "unit": "%"}])


@pytest.fixture
def data_dir(tmp_path):
    (tmp_path / "live_watchlist.json").write_text(
        json.dumps({"symbols": [{"ticker": "SPY", "group": "indices"}]}))
    pd.DataFrame({"date": ["2026-12-22"]}).to_parquet(tmp_path / "benchmark.parquet")
    pd.DataFrame({"ticker": ["SPY"], "date": ["2026-12-22"], "close": [10.0]}).to_parquet(
        tmp_path / "bars.parquet")
    cols = ["ticker", "report_date", "timing", "actual", "estimate"]
    for f in ("earnings", "earnings_upcoming"):
        pd.DataFrame(columns=cols).to_parquet(tmp_path / f"{f}.parquet")
    return str(tmp_path)


def _saved(data_dir):
    with open(os.path.join(data_dir, "briefing.json")) as f:
        return json.load(f)


class Clock:
    def __init__(self, start):
        self.t = start

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += dt.timedelta(seconds=s)


def test_failed_quotes_are_marked_failed(data_dir, caplog):
    pb.run(data_dir, FakeAdapter(quotes=[False]), now=_at(8, 45))
    out = _saved(data_dir)
    assert out["status"] == "failed" and out["priced"] == 0
    assert "SECRET" not in caplog.text and "SECRET" not in json.dumps(out)


def test_quotes_that_answer_with_nothing_are_failed_too(data_dir):
    a = FakeAdapter()
    a.fetch_extended_quotes = lambda t: pd.DataFrame(columns=["ticker", "last", "eth_price", "eth_time"])
    assert pb.run(data_dir, a, now=_at(8, 45))["status"] == "failed"


def test_missing_calendar_is_partial(data_dir):
    out = pb.run(data_dir, FakeAdapter(events=[False]), now=_at(8, 45))
    assert out["status"] == "partial" and out["priced"] == 1


def test_a_failed_refresh_keeps_the_same_days_good_briefing(data_dir):
    pb.run(data_dir, FakeAdapter(), now=_at(8, 45))
    pb.run(data_dir, FakeAdapter(quotes=[False]), now=_at(9, 15))
    out = _saved(data_dir)
    assert out["status"] == "ok" and out["priced"] == 1
    assert out["generated_at"].startswith("2026-12-23T08:45")
    assert out["refresh_failed_at"].startswith("2026-12-23T09:15")


def test_a_failure_replaces_yesterdays_briefing(data_dir):
    pb.run(data_dir, FakeAdapter(), now=_at(8, 45, day=22))
    pb.run(data_dir, FakeAdapter(quotes=[False]), now=_at(8, 45))
    out = _saved(data_dir)
    assert out["today"] == "2026-12-23" and out["status"] == "failed"


def test_new_prices_keep_the_calendar_fetched_earlier_today(data_dir):
    pb.run(data_dir, FakeAdapter(), now=_at(8, 45))
    pb.run(data_dir, FakeAdapter(events=[False], price=12.0), now=_at(9, 15))
    out = _saved(data_dir)
    assert out["status"] == "ok" and out["watchlist"][0]["price"] == 12.0
    assert [e["event"] for e in out["economy"]["today"]] == ["GDP"]


def test_retries_until_the_vendor_answers(data_dir):
    a, c = FakeAdapter(quotes=[False, False, True]), Clock(_at(8, 45))
    out = pb.run_until_ok(data_dir, a, clock=c.now, sleep=c.sleep)
    assert out["status"] == "ok" and a.calls == 3
    assert _saved(data_dir)["retrying"] is False


def test_retries_stop_at_the_open(data_dir):
    a, c = FakeAdapter(quotes=[False]), Clock(_at(9, 15))
    out = pb.run_until_ok(data_dir, a, clock=c.now, sleep=c.sleep)
    assert out["status"] == "failed" and c.t < _at(9, 30) and a.calls == 3
    assert _saved(data_dir)["retrying"] is False


def test_a_launch_after_the_open_tries_once(data_dir):
    a, c = FakeAdapter(quotes=[False]), Clock(_at(13, 0))
    pb.run_until_ok(data_dir, a, clock=c.now, sleep=c.sleep)
    assert a.calls == 1
