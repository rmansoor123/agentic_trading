import datetime as dt
import json
import os

import pytest

from barstore import job_status as J
from barstore.market_calendar import ET


def _at(day, h, m=0):
    return dt.datetime(2026, 12, day, h, m, tzinfo=ET)


def _put(d, path, obj):
    p = os.path.join(d, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(obj, f)


def _good(d, day="2026-12-22", leads="2026-12-22", rounds=79):
    _put(d, "briefing.json", {"today": day, "status": "ok", "priced": 400})
    _put(d, "jobs/live_stream.json", {"day": day, "running": True, "started_at": f"{day}T09:20:05-05:00"})
    _put(d, "jobs/live_quotes.json", {"day": day, "pace": "normal", "session_rounds": rounds,
                                      "last_round_at": f"{day}T16:20:00-05:00"})
    _put(d, "options/status.json", {"date": day, "status": "ok", "underlyings": 529, "late": 0})
    _put(d, "eod_status.json", {"session": leads})
    _put(d, "jobs/nightly.json", {"finished_at": f"{day}T14:43:00+00:00"})
    _put(d, "jobs/backup.json", {"finished_at": f"{day}T14:42:00+00:00"})
    _put(d, "jobs/weekly.json", {"finished_at": "2026-12-20T13:50:00+00:00"})
    _put(d, "schwab/token.json", {"refresh_expires_at": _at(28, 18).timestamp()})


def _states(d, now):
    # the headline collector runs around the clock (its own checks: tests/test_news_store.py)
    _put(d, "jobs/news.json", {"finished_at": (now - dt.timedelta(minutes=20)).isoformat(), "answered": 41, "feeds": 41})
    return {r["job"]: r["state"] for r in J.report(d, now)["jobs"]}


def test_a_good_day_is_all_ok_that_evening_and_the_next_early_morning(tmp_path):
    d = str(tmp_path)
    _good(d)
    for now in (_at(22, 21), _at(23, 7)):
        assert set(_states(d, now).values()) == {"ok"}


def test_an_outage_day_flags_every_job_that_left_nothing(tmp_path):
    d = str(tmp_path)
    _good(d)
    s = _states(d, _at(23, 20, 30))
    assert {j for j, v in s.items() if v == "problem"} == {
        "Pre-market briefing", "Live stream", "Live quotes", "Options snapshot", "Evening leads",
        "Morning data top-up", "Backup"}


def test_holidays_and_weekends_expect_nothing_new(tmp_path):
    d = str(tmp_path)
    _good(d, "2026-12-24", "2026-12-24", rounds=43)            # early close: 43 rounds is a full day
    for now in (_at(25, 15), _at(26, 15), _at(28, 6)):
        s = _states(d, now)
        assert s.pop("Schwab login") in ("ok", "problem")
        s.pop("Weekly signal tests")
        assert set(s.values()) == {"ok"}, (now, s)


def test_leads_are_waiting_between_the_close_and_the_evening(tmp_path):
    d = str(tmp_path)
    _good(d)
    assert _states(d, _at(23, 17))["Evening leads"] == "waiting"


@pytest.mark.parametrize("path,change,job", [
    ("briefing.json", {"status": "failed", "priced": 0}, "Pre-market briefing"),
    ("jobs/live_stream.json", {"started_at": "2026-12-22T09:45:00-05:00"}, "Live stream"),
    ("jobs/live_stream.json", {"running": False}, "Live stream"),
    ("jobs/live_quotes.json", {"session_rounds": 40}, "Live quotes"),
    ("jobs/live_quotes.json", {"stopped": "budget"}, "Live quotes"),
    ("options/status.json", {"late": 528}, "Options snapshot"),
    ("options/status.json", {"status": "partial", "underlyings": 90}, "Options snapshot"),
    ("schwab/token.json", {"refresh_expires_at": _at(23, 12).timestamp()}, "Schwab login"),
])
def test_each_kind_of_trouble_is_flagged(tmp_path, path, change, job):
    d = str(tmp_path)
    _good(d)
    with open(os.path.join(d, path)) as f:
        old = json.load(f)
    _put(d, path, {**old, **change})
    s = _states(d, _at(22, 21))
    assert s.pop(job) == "problem" and set(s.values()) == {"ok"}


def test_a_stalled_poller_shows_during_the_session(tmp_path):
    d = str(tmp_path)
    _good(d)
    _put(d, "jobs/live_quotes.json", {"day": "2026-12-22", "pace": "normal",
                                      "last_round_at": "2026-12-22T11:00:00-05:00"})
    assert _states(d, _at(22, 11, 10))["Live quotes"] == "ok"
    assert _states(d, _at(22, 12))["Live quotes"] == "problem"


def test_no_records_is_unknown_and_a_broken_one_is_a_problem(tmp_path):
    d = str(tmp_path)
    assert _states(d, _at(22, 21))["Live quotes"] == "unknown"
    os.makedirs(os.path.join(d, "jobs"), exist_ok=True)
    _put(d, "jobs/live_quotes.json", {"day": None})
    assert _states(d, _at(22, 21))["Live quotes"] == "problem"
