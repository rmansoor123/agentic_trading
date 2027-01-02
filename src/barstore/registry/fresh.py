"""Which session is it, which session does each output belong to, and may it be used for the next trade? A job can finish well and still leave something old: both are said, apart.
  evening    made from the close of a session; must be of the last one that is over, from 8 PM New York time on
  morning    made before the open of a trading day; of no use for any other day
  live       must be of the session that is running
States: current; waiting (a newer one is not due yet); market closed (made on a day without trading); earlier session; partial; missing."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd

from barstore import job_status
from barstore.market_calendar import ET, is_trading_day, session_close

CURRENT, WAITING, CLOSED, EARLIER, PARTIAL, MISSING = "current", "waiting", "market closed", "earlier session", "partial", "missing"
USABLE = (CURRENT, WAITING)
EVENING_DUE, MORNING_DUE = dt.time(20, 0), dt.time(9, 15)
REAL, DELAYED, CLOSE, BEFORE, SLOW = "real time", "delayed 15 to 20 minutes", "prices of the close", "prices before the open", "published late by its source"
# key: (name, pages that show it, file, how to find its session, kind of data)
EVENING = {
    "bars": ("Daily prices", ("system", "market", "industries"), None, None),
    "plan": ("Morning plan", ("plan",), "plan.json", "as_of"), "focus": ("Today's short list", ("",), "focus.json", "as_of"), "practice": ("Practice trades", ("practice",), "practice_plans.json", "as_of"),
    "system": ("Trading system", ("system",), "system.json", "as_of"), "signals": ("Strategies of the evening", ("system", "journal"), "strategy_signals.json", "as_of"), "journal": ("Lead journal", ("journal",), "opportunity/journal.json", "as_of"),
    "intel": ("Ranked setups and Forming now", ("horizons",), "opportunity/intel.json", "as_of"), "quant": ("Predicted lists", ("horizons",), "opportunity/quant.json", "as_of"), "board": ("Opportunity board", ("horizons",), "opportunity/board.json", "as_of"),
    "registry": ("Register of opportunities", ("horizons",), "opportunity/registry.json", "as_of"), "movers": ("News movers", ("movers",), "movers.json", "as_of"), "running": ("Running groups", ("running",), "running.json", "as_of"), "screens": ("Screens", ("screener",), "screens.json", "as_of"),
    "waves": ("Waves", ("system",), "waves.json", "as_of"), "themes": ("Themes", ("themes",), "themes.json", "as_of"), "portfolio": ("Portfolio", ("portfolio",), "portfolio.json", "as_of"),
}
SECTIONS = ("macro", "board", "company_cds", "fx", "countries", "industries", "news", "movers", "news_trades", "trending", "correlation")
AROUND = {"morning": ("briefing", "morning"), "plan": ("plan", "morning"), "trending": ("morning",), "live": ("stream", "quotes"), "correlation": ("morning",)}


def _json(p: Path) -> dict | None:
    """None: not there; {}: there and unreadable."""
    try:
        d = json.loads(p.read_text())
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}


def day_words(d: str | dt.date | None) -> str:
    d = dt.date.fromisoformat(d) if isinstance(d, str) else d
    return "an unknown day" if d is None else f"{d:%a %b} {d.day}"


def before(d: dt.date) -> dt.date:
    d -= dt.timedelta(days=1)
    while not is_trading_day(d):
        d -= dt.timedelta(days=1)
    return d


def after(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while not is_trading_day(d):
        d += dt.timedelta(days=1)
    return d


def clock(now: dt.datetime) -> dict:
    """Where we are: today, its phase, the last session that is over, the one that runs, the next one."""
    now = now.astimezone(ET)
    d, close = now.date(), session_close(now.date())
    start = dt.datetime.combine(d, dt.time(9, 30), tzinfo=ET)
    phase = "closed" if close is None else "before the open" if now < start else "open" if now < close else "after the close"
    last = d if phase == "after the close" else before(d)
    nxt = d if phase == "before the open" else after(d)
    why = "" if close else "a weekend" if d.weekday() >= 5 else "a holiday"
    words = {"closed": f"The market is closed today ({why}). The last session was {day_words(last)}, the next is {day_words(nxt)}.", "before the open": f"Before the open of {day_words(d)}. The last session was {day_words(last)}.", "open": f"The session of {day_words(d)} is running.", "after the close": f"The session of {day_words(d)} is over. The next is {day_words(nxt)}."}[phase]
    return {"now": now.isoformat(timespec="minutes"), "today": d.isoformat(), "trading_day": close is not None, "phase": phase, "early_close": bool(close and close.time() < dt.time(16)), "last_session": last.isoformat(), "running": d.isoformat() if phase == "open" else None, "next_session": nxt.isoformat(), "words": words}


def evening(session: str | None, c: dict, now: dt.datetime, readable: bool = True) -> tuple[str, str]:
    """(state, words) of something made from a close."""
    if not readable:
        return MISSING, "The file is not there or cannot be read"
    if not session:
        return MISSING, "It does not say which session it is of"
    last = c["last_session"]
    if session > last:
        return PARTIAL, f"Of {day_words(session)}, a session that is not over"
    if session == last:
        return CURRENT, f"Of {day_words(session)}, the last session"
    due = dt.datetime.combine(dt.date.fromisoformat(last), EVENING_DUE, tzinfo=ET)
    if session == before(dt.date.fromisoformat(last)).isoformat() and now.astimezone(ET) < due:
        return WAITING, f"Of {day_words(session)}. The one of {day_words(last)} is due by 5:00 PM PT"
    return EARLIER, f"Of {day_words(session)}, but the last session was {day_words(last)}"


def morning(today: str | None, last: str | None, c: dict, now: dt.datetime, readable: bool = True, complete: bool = True) -> tuple[str, str]:
    """(state, words) of something made before an open. today: the day it was made; last: the session its closes are from."""
    if not readable or not today:
        return MISSING, "The file is not there or cannot be read"
    d = dt.date.fromisoformat(today)
    now = now.astimezone(ET)
    nxt = f"The next is due {day_words(c['next_session'] if c['phase'] != 'before the open' else c['today'])} at 5:45 AM PT"
    if not is_trading_day(d):
        return CLOSED, f"Made on {day_words(d)}, when the market was closed. Its prices are from {day_words(last)} or before, and it is not for any open. {nxt}"
    want = now.date() if c["trading_day"] and now.time() >= MORNING_DUE else None
    if want and d < want or not want and d < dt.date.fromisoformat(c["last_session"]):
        return EARLIER, f"Made before the open of {day_words(d)}, not for today"
    if last and last != before(d).isoformat():
        return EARLIER, f"Made for {day_words(d)}, but with the closes of {day_words(last)} instead of {day_words(before(d))}"
    if not complete:
        return PARTIAL, f"Made for {day_words(d)}, but parts are missing"
    if d.isoformat() == c["today"] and c["phase"] in ("before the open", "open"):
        return CURRENT, f"Made before the open of {day_words(d)}"
    return WAITING, f"Made before the open of {day_words(d)}, which has passed. {nxt}"


def live(record: dict | None, c: dict, now: dt.datetime, late: dt.timedelta, field: str) -> tuple[str, str]:
    """(state, words) of a feed of the running session."""
    if record is None or not record:
        return MISSING, "No run on record"
    if c["phase"] != "open":
        return CLOSED if c["phase"] == "closed" else WAITING, f"Nothing is streaming: {c['words'][0].lower()}{c['words'][1:]} The last data is of {day_words(record.get('day'))}"
    if record.get("day") != c["today"]:
        return EARLIER, f"The last data is of {day_words(record.get('day'))}"
    at = record.get(field)
    t = dt.datetime.fromisoformat(at).astimezone(ET) if at else None
    if t is None or now.astimezone(ET) - t > late:
        return EARLIER, "No new data " + (f"since {job_status._pt(t)}" if t else "today")
    return CURRENT, f"Last data at {job_status._pt(t)}"


def report(data_dir, now: dt.datetime | None = None) -> dict:
    data, now = Path(data_dir), (now or dt.datetime.now(ET)).astimezone(ET)
    c, rows = clock(now), []
    def add(key, name, pages, need, kind, session, built, state, words, missing=()):
        rows.append({"key": key, "name": name, "pages": list(pages), "need": need, "data": kind, "session": session, "built_at": built, "state": state, "usable": state in USABLE, "words": words, "missing": list(missing)})
    for key, (name, pages, f, field) in EVENING.items():
        if f is None:
            p = data / "bars.parquet"
            x = pd.read_parquet(p, columns=["date"], filters=[("ticker", "==", "SPY")])["date"].astype(str) if p.exists() else pd.Series(dtype=str)
            session, d = (x.max() if len(x) else None), {}
            ok = len(x) > 0
        else:
            d = _json(data / f)
            ok, d = bool(d), d or {}
            session = d.get(field)
        state, words = evening(session, c, now, ok)
        gone = []
        if key == "registry":
            gone = [m for m, t in (d.get("modules") or {}).items() if t.get("problem") and m != "morning"]
        elif isinstance(d.get("missing"), list):
            gone = [str(x) for x in d["missing"]]
        if gone and state in USABLE:
            state, words = PARTIAL, words + f". Without: {', '.join(gone)}"
        add(key, name, pages, "the last session that is over", CLOSE, session, d.get("updated") or d.get("generated_at"), state, words, gone)
    b = _json(data / "briefing.json")
    state, words = morning((b or {}).get("today"), (b or {}).get("last_session"), c, now, bool(b), (b or {}).get("status", "ok") == "ok")
    add("briefing", "Pre-market briefing", ("morning",), "the open of the day", BEFORE, (b or {}).get("last_session"), (b or {}).get("generated_at"), state, words)
    m = _json(data / "morning.json")
    late = [k for k in SECTIONS if (m or {}).get(k) is not None and ((m or {})[k].get("today") or "") < ((m or {}).get("today") or "")] + [k for k in SECTIONS if m and m.get(k) is None] + [str(x) for x in (m or {}).get("failed") or []]
    state, words = morning((m or {}).get("today"), (m or {}).get("last_session"), c, now, bool(m), not late)
    add("morning", "Macro view, news and trending", ("morning", "trending", "plan"), "the open of the day", BEFORE, (m or {}).get("last_session"), ((m or {}).get("macro") or {}).get("generated_at"), state, words, dict.fromkeys(late))
    for key, name, f, field, kind, gap in (("stream", "Live stream", "live_stream.json", "last_tick_at", REAL, dt.timedelta(minutes=5)), ("quotes", "Live quotes", "live_quotes.json", "last_round_at", DELAYED, job_status.STALLED)):
        s = _json(data / "jobs" / f)
        if key == "stream" and s and "last_tick_at" not in s and s.get("day") == c["today"] and s.get("running"):
            s = s | {"last_tick_at": now.isoformat()}                                 # the job writes no time of the last price: running is all that is known
        state, words = live(s, c, now, gap, field)
        if key == "stream" and state == CURRENT:
            words = "Running; the page shows the time of each price"
        add(key, name, ("live",), "the session that is running", kind, (s or {}).get("day"), (s or {}).get(field) or (s or {}).get("started_at"), state, words)
    from barstore.registry import options as OP
    have = OP.days(data)
    state, words = evening(have[-1] if have else None, c, now, bool(have))
    gaps = _gaps(have)
    add("options", "Option chains", ("analyze",), "the last session that is over", "35 minutes before the close; its source is delayed", have[-1] if have else None, None, state, words + (f". {len(gaps)} sessions since the first are missing" if gaps else ""), [])
    si = data / "flow/short_interest.parquet"
    if si.exists():
        x = pd.read_parquet(si, columns=["settlement_date"])["settlement_date"].astype(str).max()
        add("short_interest", "Shares sold short", ("analyze",), "twice a month", SLOW, x, None, CURRENT if (now.date() - dt.date.fromisoformat(x)).days <= 32 else EARLIER, f"As of {day_words(x)}; published about two weeks later")
    close = {r["key"]: r["session"] for r in rows if r["need"] == "the last session that is over" and r["session"] and r["key"] != "options"}
    main = max(set(close.values()), key=list(close.values()).count) if close else None
    apart = [{"key": k, "session": s, "others": main} for k, s in close.items() if s != main]
    jobs = job_status.report(str(data), now)
    return {**c, "sources": rows, "compatible": not apart, "apart": apart, "jobs_ok": sum(j["state"] == "ok" for j in jobs["jobs"]), "jobs_problem": jobs["problems"], "unusable": [r["key"] for r in rows if not r["usable"]], "note": "A job that finished is not the same as an output that can be used: a job can run well on a holiday and leave prices of the session before."}


def _gaps(days: list[str]) -> list[str]:
    out, have = [], set(days)
    d = dt.date.fromisoformat(days[0]) if days else None
    while d and d.isoformat() < days[-1]:
        d = after(d)
        if d.isoformat() not in have:
            out.append(d.isoformat())
    return out


def for_page(r: dict, page: str) -> dict:
    """What a page has to say about its data: nothing when all of it is current."""
    mine = [s for s in r["sources"] if page in s["pages"]]
    bad = [s for s in mine if not s["usable"]]
    return {"closed": r["phase"] == "closed", "words": r["words"], "warn": [{"name": s["name"], "state": s["state"], "words": s["words"]} for s in bad], "sessions": sorted({s["session"] for s in mine if s["session"]})}
