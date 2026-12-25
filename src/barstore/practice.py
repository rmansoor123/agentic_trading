"""Practice trades: every name on the one list, sold short at the next open and bought back at the
close HOLD sessions after the list (the frozen rule of barstore.focus). No real money, no orders.

The log only grows. A list is written down before the session it trades in, or not at all, so no
trade can be added after its result is known. Results are worked out again each night from prices.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from barstore.focus import FREEZE_SESSIONS, HOLD

FIRST_LIST = "2026-12-24"                 # traded at the open of Monday 2026-12-28
STAKE = 1000.0                            # the same amount in every trade, only to show dollars
COLUMNS = ["as_of", "ticker", "name", "rank", "strength", "ref_close", "recorded_at"]
ET = ZoneInfo("America/New_York")


def in_time(as_of: str, now: dt.datetime, next_session: str) -> bool:
    """The list can still be traded: `now` is before 9:30 ET of the session after `as_of`."""
    opens = dt.datetime.combine(dt.date.fromisoformat(next_session), dt.time(9, 30), ET)
    return as_of >= FIRST_LIST and now < opens


def record(log: pd.DataFrame, focus: dict, now: dt.datetime, next_session: str) -> pd.DataFrame:
    """The log with this list added once; unchanged when it is known already or too late."""
    as_of = focus.get("as_of")
    if not as_of or as_of in set(log["as_of"]) or not in_time(as_of, now, next_session):
        return log
    new = pd.DataFrame([{"as_of": as_of, "ticker": x["ticker"], "name": x["name"], "rank": int(x["rank"]),
                         "strength": float(x["strength"]), "ref_close": float(x["close"]),
                         "recorded_at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds")}
                        for x in focus["leads"]], columns=COLUMNS)
    return new if log.empty else pd.concat([log, new], ignore_index=True)


def trades(log: pd.DataFrame, bars: dict[str, pd.DataFrame], spy: pd.DataFrame) -> list[dict]:
    """Every logged trade with its result so far. `bars` and `spy`: adjusted open/high/close by date.
    status: waiting (its session has not traded), open, closed, or no_fill (it did not trade at the
    open it needed). A short's gain is entry / exit in its favour: +0.10 is 10% made."""
    days = list(spy.index)
    out = []
    for r in log.to_dict("records"):
        row = {k: r[k] for k in ("as_of", "ticker", "name", "rank")} | {
            "status": "waiting", "days": 0, "entry_date": None, "entry": None, "exit_date": None, "last": None,
            "ret": None, "vs_spy": None, "worst": None}
        out.append(row)
        after = [d for d in days if d > r["as_of"]][:HOLD]
        if not after:
            continue
        b = bars.get(r["ticker"])
        b = b[b.index.isin(after)] if b is not None else None
        if b is None or after[0] not in b.index or not b.loc[after[0], "open"] > 0:
            row["status"] = "no_fill"
            continue
        entry, last = float(b.loc[after[0], "open"]), float(b["close"].iloc[-1])
        ret = 1 - last / entry
        market = float(spy.loc[after[-1], "close"] / spy.loc[after[0], "open"] - 1)
        closed = len(after) == HOLD
        row.update(status="closed" if closed else "open", days=len(after), entry_date=after[0], entry=entry,
                   exit_date=after[-1] if closed else None, last=last, ret=ret, vs_spy=ret + market,
                   worst=min(0.0, 1 - float(b["high"].max()) / entry))
    return out


def totals(rows: list[dict]) -> dict:
    """Closed trades, plus what the open ones show so far."""
    done = [r for r in rows if r["status"] == "closed"]
    live = [r for r in rows if r["status"] == "open"]
    out = {"closed": len(done), "open": len(live), "waiting": sum(r["status"] == "waiting" for r in rows),
           "no_fill": sum(r["status"] == "no_fill" for r in rows), "open_dollars": STAKE * sum(r["ret"] for r in live)}
    if done:
        n = len(done)
        out |= {"dollars": STAKE * sum(r["ret"] for r in done), "ret": sum(r["ret"] for r in done) / n,
                "vs_spy": sum(r["vs_spy"] for r in done) / n, "win": sum(r["ret"] > 0 for r in done) / n,
                "worst": min(r["ret"] for r in done)}
    return out


def view(rows: list[dict], borrow: dict[str, bool]) -> dict:
    """The page: trades newest first, totals for all and for the names marked as shortable."""
    rows = [{**r, "can_short": borrow.get(f"{r['as_of']}|{r['ticker']}")} for r in rows]
    lists = sorted({r["as_of"] for r in rows if r["status"] != "waiting"})
    checked = [r for r in rows if r["can_short"] is not None]
    yes = [r for r in checked if r["can_short"]]
    return {"stake": STAKE, "hold": HOLD, "lists": len(lists), "lists_needed": FREEZE_SESSIONS,
            "totals": totals(rows), "shortable": {"checked": len(checked), "yes": len(yes), "totals": totals(yes)},
            "trades": sorted(rows, key=lambda r: (r["as_of"], -r["rank"]), reverse=True)}


def stopped_return(opens, highs, closes, stop: float | None) -> float:
    """A short's gain from the first open to the last close, leaving at `stop` above the entry if the
    stock trades there first, or at the open when it opens beyond it."""
    entry = opens[0]
    if stop is not None:
        level = entry * (1 + stop)
        for i, (o, h) in enumerate(zip(opens, highs)):
            if h >= level:
                return 1 - (max(o, level) if i else level) / entry
    return 1 - closes[-1] / entry
