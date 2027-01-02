"""No output of an earlier session may pass for the current one."""
import datetime as dt
import json

import pandas as pd
import pytest

from barstore.intraday.movers import compute_movers
from barstore.market_calendar import ET
from barstore.registry import fresh as F

T = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=ET)


@pytest.mark.parametrize("now, phase, last, nxt", [
    ("2027-01-01T10:00", "closed", "2026-12-31", "2027-01-04"),            # New Year's Day
    ("2027-01-02T10:00", "closed", "2026-12-31", "2027-01-04"),            # Saturday
    ("2027-01-04T08:00", "before the open", "2026-12-31", "2027-01-04"),
    ("2027-01-04T10:00", "open", "2026-12-31", "2027-01-05"),
    ("2027-01-04T16:30", "after the close", "2027-01-04", "2027-01-05"),
    ("2026-12-24T13:30", "after the close", "2026-12-24", "2026-12-28"),   # closes at 1 PM
    ("2027-01-18T12:00", "closed", "2027-01-15", "2027-01-19"),            # Martin Luther King day
])
def test_the_clock(now, phase, last, nxt):
    c = F.clock(T(now))
    assert (c["phase"], c["last_session"], c["next_session"]) == (phase, last, nxt)


def ev(session, now):
    return F.evening(session, F.clock(T(now)), T(now))[0]


def test_evening_outputs():
    assert ev("2026-12-31", "2027-01-02T10:00") == F.CURRENT                # a weekend does not age them
    assert ev("2026-12-31", "2027-01-04T17:00") == F.WAITING                # tonight's run is not due yet
    assert ev("2026-12-31", "2027-01-04T20:30") == F.EARLIER
    assert ev("2026-12-30", "2027-01-04T10:00") == F.EARLIER
    assert ev("2027-01-04", "2027-01-04T10:00") == F.PARTIAL                # of a session that still runs
    assert ev(None, "2027-01-04T10:00") == F.MISSING


def mo(today, last, now, **k):
    return F.morning(today, last, F.clock(T(now)), T(now), **k)


def test_a_briefing_of_a_holiday_is_for_no_open():
    state, words = mo("2027-01-01", "2026-12-31", "2027-01-01T10:00")
    assert state == F.CLOSED and "market was closed" in words and "Mon Jan 4" in words
    assert mo("2027-01-01", "2026-12-31", "2027-01-04T08:00")[0] == F.CLOSED


def test_morning_outputs():
    assert mo("2027-01-04", "2026-12-31", "2027-01-04T09:20")[0] == F.CURRENT
    assert mo("2027-01-04", "2026-12-30", "2027-01-04T09:20")[0] == F.EARLIER     # the closes of the wrong session
    assert mo("2027-01-04", "2026-12-31", "2027-01-05T09:20")[0] == F.EARLIER     # yesterday's, and today's is due
    assert mo("2027-01-04", "2026-12-31", "2027-01-05T07:00")[0] == F.WAITING
    assert mo("2027-01-04", "2026-12-31", "2027-01-04T09:20", complete=False)[0] == F.PARTIAL
    assert mo(None, None, "2027-01-04T09:20")[0] == F.MISSING


def test_a_delayed_feed():
    c, now, late = F.clock(T("2027-01-04T12:00")), T("2027-01-04T12:00"), dt.timedelta(minutes=35)
    at = lambda s, day="2027-01-04": F.live({"day": day, "x": T(s).isoformat()}, c, now, late, "x")[0]
    assert at("2027-01-04T11:40") == F.CURRENT and at("2027-01-04T11:00") == F.EARLIER and at("2026-12-31T12:00", "2026-12-31") == F.EARLIER
    assert F.live(None, c, now, late, "x")[0] == F.MISSING
    n = T("2027-01-01T12:00")
    assert F.live({"day": "2027-01-01", "x": n.isoformat()}, F.clock(n), n, late, "x")[0] == F.CLOSED


def folder(tmp_path, **over):
    (tmp_path / "opportunity").mkdir(exist_ok=True)
    pd.DataFrame({"ticker": ["SPY"], "date": ["2026-12-31"], "close": [1.0]}).to_parquet(tmp_path / "bars.parquet")
    for k, (_, _, f, field) in F.EVENING.items():
        if f:
            (tmp_path / f).write_text(json.dumps({field: over.get(k, "2026-12-31")}))
    (tmp_path / "briefing.json").write_text(json.dumps({"today": "2027-01-01", "last_session": "2026-12-31", "status": "ok"}))
    return tmp_path


def test_a_job_may_be_fine_and_its_output_not(tmp_path):
    r = F.report(folder(tmp_path), T("2027-01-01T10:00"))
    b = next(s for s in r["sources"] if s["key"] == "briefing")
    assert not b["usable"] and b["state"] == F.CLOSED and "briefing" in r["unusable"]
    p = F.for_page(r, "morning")
    assert p["closed"] and [w["name"] for w in p["warn"]][0] == "Pre-market briefing"


def test_outputs_of_two_sessions_do_not_fit_together(tmp_path):
    r = F.report(folder(tmp_path, board="2026-12-30"), T("2027-01-02T10:00"))
    assert not r["compatible"] and r["apart"] == [{"key": "board", "session": "2026-12-30", "others": "2026-12-31"}]


def test_partial_and_broken_outputs(tmp_path):
    d = folder(tmp_path)
    (d / "opportunity/registry.json").write_text(json.dumps({"as_of": "2026-12-31", "modules": {"plan": {"problem": "x"}, "morning": {"problem": "x"}}}))
    (d / "waves.json").write_text("{broken")
    (d / "themes.json").unlink()
    r = {s["key"]: s for s in F.report(d, T("2027-01-02T10:00"))["sources"]}
    assert r["registry"]["state"] == F.PARTIAL and r["registry"]["missing"] == ["plan"]
    assert r["waves"]["state"] == r["themes"]["state"] == F.MISSING


def test_live_movers_on_a_day_without_a_quote():
    h = pd.DataFrame({"ticker": ["AAA"], "name": ["A"], "sector": ["S"], "weight": [.1]})
    q = pd.DataFrame({c: pd.Series(dtype=object) for c in ("ticker", "ts", "open", "high", "low", "close", "volume", "prev_close", "polled_at")})
    out = compute_movers(h, q, "2027-01-01")
    assert out["n_fresh"] == 0
