"""Did every scheduled job do its work? One row per job, judged on what it left behind.

Each job is due at a time on each trading day. The latest day whose due time has passed is
checked: a job that never started leaves old evidence, so silence shows up as a problem — the
way the 2026-12-23 outage did not. Jobs in progress for a newer day are "waiting".

States: ok, problem, waiting, unknown (the job has not recorded a run since records began).
"""
from __future__ import annotations

import datetime as dt
import json
import os

from barstore.market_calendar import ET, is_trading_day, session_close
from barstore.schwab import snapshots

OPEN = dt.time(9, 30)
POLL_MINUTES = 5
STALLED = dt.timedelta(minutes=35)      # longer than two rounds at the poller's slow pace
MIN_ROUNDS = 0.9
LOGIN_WARN_DAYS = 2.0
NEWS_STALE = dt.timedelta(hours=3)


def record(data_dir: str, job: str, payload: dict) -> None:
    """Write a job's lasting record (data/jobs/<job>.json)."""
    path = os.path.join(data_dir, "jobs", f"{job}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(payload, f, indent=1, default=str)
    os.replace(path + ".tmp", path)


def _load(data_dir: str, *parts: str) -> dict:
    try:
        with open(os.path.join(data_dir, *parts)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _at(day: dt.date, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(hour, minute), tzinfo=ET)


def _time(iso: str | None) -> dt.datetime | None:
    return dt.datetime.fromisoformat(iso).astimezone(ET) if iso else None


def _pt(t: dt.datetime) -> str:
    return (t - dt.timedelta(hours=3)).strftime("%-I:%M %p PT")


def last_due(now: dt.datetime, due) -> dt.date:
    """Latest trading day whose `due(day)` has passed."""
    d = now.date()
    while not (is_trading_day(d) and due(d) <= now):
        d -= dt.timedelta(days=1)
    return d


def _briefing(data_dir, now):
    day = last_due(now, lambda d: _at(d, 9, 15)).isoformat()
    b = _load(data_dir, "briefing.json")
    if b.get("today", "") < day:
        return "problem", f"No briefing was built for {day}", b.get("today")
    if b.get("status", "ok" if b.get("priced") else "failed") == "failed":
        return "problem", f"No pre-market prices for {b['today']}", b["today"]
    if b.get("status") == "partial":
        return "problem", "The economic calendar is missing", b["today"]
    m = _load(data_dir, "morning.json")
    if m:                                    # absent only before its first run
        late = [n for k, n in (("macro", "macro view"), ("board", "markets board"), ("company_cds", "company CDS"), ("fx", "currencies"), ("countries", "country news"), ("industries", "industries"),
                                 ("news", "market news"), ("movers", "pre-market movers"), ("news_trades", "news trades"), ("trending", "trending stocks"), ("correlation", "index correlation"))
                if k in m and ((m[k] or {}).get("today") or "") < day]
        if late:
            return "problem", f"Missing this morning: {', '.join(late)}", b["today"]
    return "ok", f"{b['priced']} names priced", b["today"]


def _stream(data_dir, now):
    day = last_due(now, lambda d: _at(d, 9, 40)).isoformat()
    s = _load(data_dir, "jobs", "live_stream.json")
    if not s:
        return "unknown", "No run recorded yet", None
    if s["day"] < day:
        return "problem", f"The stream did not start on {day}", s["day"]
    if not s.get("running"):
        return "problem", "The stream was asked to start but is not running", s["day"]
    started = _time(s["started_at"])
    if started.time() > OPEN:
        return "problem", f"Started late, at {_pt(started)}, so opening alerts were missed", s["day"]
    return "ok", f"Started at {_pt(started)}", s["day"]


def _quotes(data_dir, now):
    s = _load(data_dir, "jobs", "live_quotes.json")
    if not s:
        return "unknown", "No run recorded yet", None
    today, close = now.date(), session_close(now.date())
    if close and _at(today, 10) <= now <= close:                    # during the session
        last = _time(s.get("last_round_at")) if s["day"] == today.isoformat() else None
        if s.get("stopped") and s["day"] == today.isoformat():
            return "problem", f"Stopped early: {s['stopped']}", s["day"]
        if last is None or now - last > STALLED:
            return "problem", "No quotes collected " + (f"since {_pt(last)}" if last else "today"), s["day"]
        return "ok", f"Collecting, last at {_pt(last)}", s["day"]
    day = last_due(now, lambda d: session_close(d) + dt.timedelta(minutes=30))
    if s["day"] > day.isoformat():
        return "waiting", "Starts at the open", s["day"]
    if s["day"] < day.isoformat():
        return "problem", f"Nothing was collected on {day}", s["day"]
    if s.get("stopped"):
        return "problem", f"Stopped early: {s['stopped']}", s["day"]
    expected = int((session_close(day) - _at(day, 9, 30)).total_seconds() // 60 // POLL_MINUTES) + 1
    if s.get("pace", "normal") != "normal":
        expected = 0                                                 # slowed on purpose
    got = int(s.get("session_rounds", 0))
    if got < MIN_ROUNDS * expected:
        return "problem", f"Only {got} of {expected} rounds — the Mac may have slept", s["day"]
    return "ok", f"{got} rounds", s["day"]


def _options(data_dir, now):
    day = last_due(now, lambda d: session_close(d) + dt.timedelta(minutes=15)).isoformat()
    s = snapshots.read_status(data_dir)
    if not s:
        return "unknown", "No run recorded yet", None
    if s["date"] < day:
        return "problem", f"No snapshot for {day}", s["date"]
    if s["status"] != "ok":
        if s.get("reason") == "login":
            return "problem", "Schwab needs a new login", s["date"]
        if s.get("retrying"):
            return "waiting", f"{s.get('underlyings', 0)} stocks saved, still retrying", s["date"]
        return "problem", f"Only {s.get('underlyings', 0)} stocks saved", s["date"]
    late = int(s.get("late") or 0)
    if late > 0.1 * s["underlyings"]:
        return "problem", f"{late} of {s['underlyings']} stocks were fetched after the close, " \
                          "so they have no volatility figures", s["date"]
    return "ok", f"{s['underlyings']} stocks saved", s["date"]


def _leads(data_dir, now):
    s = _load(data_dir, "eod_status.json")
    if not s:
        return "unknown", "No run recorded yet", None
    due = last_due(now, lambda d: _at(d, 20)).isoformat()
    newest = last_due(now, lambda d: session_close(d)).isoformat()
    if s["session"] < due:
        return "problem", f"Leads were not rebuilt for {due}; you are seeing {s['session']}", s["session"]
    if s["session"] < newest:
        return "waiting", f"Tonight's run for {newest} is due by 5:00 PM PT", s["session"]
    return "ok", f"Leads built from the {s['session']} close", s["session"]


def _finished(name: str, due):
    def check(data_dir, now):
        s = _load(data_dir, "jobs", f"{name}.json")
        if not s:
            return "unknown", "No run recorded yet", None
        done, day = _time(s["finished_at"]), due(now)
        if done.date() < day:
            return "problem", f"Did not finish on {day}", done.date().isoformat()
        return "ok", f"Finished at {_pt(done)}", done.date().isoformat()
    return check


def _news(data_dir, now):
    s = _load(data_dir, "jobs", "news.json")
    if not s:
        return "unknown", "No run recorded yet", None
    done = _time(s["finished_at"])
    if now - done > NEWS_STALE:
        return "problem", f"No headlines saved since {done:%b %-d}, {_pt(done)}", done.date().isoformat()
    if s["answered"] < 0.7 * s["feeds"]:
        return "problem", f"Only {s['answered']} of {s['feeds']} news feeds answered", done.date().isoformat()
    return "ok", f"Last at {_pt(done)}, {s['answered']} of {s['feeds']} feeds", done.date().isoformat()


def _last_sunday(now: dt.datetime) -> dt.date:
    d = now.date() - dt.timedelta(days=(now.weekday() + 1) % 7)
    return d if _at(d, 13) <= now else d - dt.timedelta(days=7)


def _login(data_dir, now):
    end = _load(data_dir, "schwab", "token.json").get("refresh_expires_at")
    if not end:
        return "unknown", "Never logged in", None
    left = (end - now.timestamp()) / 86400
    when = dt.datetime.fromtimestamp(end, ET).strftime("%a %b %-d")
    if left <= 0:
        return "problem", "Login expired, so options snapshots are paused", None
    return ("problem" if left <= LOGIN_WARN_DAYS else "ok"), f"Login ends {when}", None


JOBS = [
    ("Pre-market briefing", "Weekdays 5:45 and 6:15 AM", _briefing),
    ("Live stream", "Weekdays 6:20 AM", _stream),
    ("Live quotes", "Every 5 minutes in market hours", _quotes),
    ("Options snapshot", "35 minutes before the close", _options),
    ("Evening leads", "Weekdays from 1:15 PM", _leads),
    ("Morning data top-up", "Weekdays 6:00 AM",
     _finished("nightly", lambda now: last_due(now, lambda d: _at(d, 11)))),
    ("Backup", "After the evening and morning runs",
     _finished("backup", lambda now: last_due(now, lambda d: _at(d, 11)))),
    ("News headlines", "Every 30 minutes while the Mac is awake", _news),
    ("Weekly signal tests", "Sundays 5:00 AM", _finished("weekly", _last_sunday)),
    ("Schwab login", "Renew every 7 days", _login),
]


def report(data_dir: str, now: dt.datetime | None = None) -> dict:
    now = (now or dt.datetime.now(ET)).astimezone(ET)
    rows = []
    for name, schedule, check in JOBS:
        try:
            state, detail, last = check(data_dir, now)
        except Exception as e:                  # noqa: BLE001 — an unreadable record is a problem to show
            state, detail, last = "problem", f"Record could not be read ({type(e).__name__})", None
        rows.append({"job": name, "schedule": schedule, "state": state, "detail": detail, "last": last})
    return {"checked_at": now.isoformat(timespec="minutes"),
            "problems": sum(r["state"] == "problem" for r in rows), "jobs": rows}
