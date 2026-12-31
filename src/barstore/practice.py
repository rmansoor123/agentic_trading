"""Practice trades: every name on a list, sold short at the next open and bought back at the close
HOLD sessions after the list. No real money, no orders. Two lists (TRACKS), both frozen:
`strongest` is the home page's (barstore.focus); `bigger` is the same score among stocks trading
$20M+ a day, which kept the edge over 13 years and should be easier to short.

The log only grows. A list is written down before the session it trades in, or not at all, so no
trade can be added after its result is known. Results are worked out again each night from prices.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from barstore.focus import FREEZE_SESSIONS, HOLD

from barstore.lab.engine import follow, walk

FIRST_LIST = "2026-12-24"                 # traded at the open of Monday 2026-12-28
STAKE = 1000.0                            # the same amount in every trade, only to show dollars
TRACKS = {                                # past: 13-year replay, scripts/run_stop_study.py
    "strongest": {"label": "Today's list", "rule": "The 10 strongest shorts of any size",
                  "past": {"vs_spy": 0.0086, "win": 0.53, "worst": -5.51, "worst_list": -0.55, "net": 0.0048}},
    "bigger": {"label": "Bigger names", "rule": "The 10 strongest shorts among stocks trading $20M or more a day",
               "past": {"vs_spy": 0.0071, "win": 0.51, "worst": -5.05, "worst_list": -0.54, "net": 0.0040}},
}
BIGGER_DOLLAR_VOLUME, TOP = 20e6, 10
SIGNALS = ("reversal_1d", "reversal_3d", "reversal_5d", "reversal_10d", "return_skew", "mfi_reversal", "earnings_surprise")
COLUMNS = ["track", "as_of", "ticker", "name", "rank", "strength", "ref_close", "recorded_at"]
ET = ZoneInfo("America/New_York")


def in_time(as_of: str, now: dt.datetime, next_session: str) -> bool:
    """The list can still be traded: `now` is before 9:30 ET of the session after `as_of`."""
    opens = dt.datetime.combine(dt.date.fromisoformat(next_session), dt.time(9, 30), ET)
    return as_of >= FIRST_LIST and now < opens


def load(log: pd.DataFrame) -> pd.DataFrame:
    """The stored log; rows from before there were two lists belong to the first."""
    return log if "track" in log.columns else log.assign(track="strongest")[COLUMNS]


def bigger(today: pd.DataFrame, signals: list) -> pd.DataFrame:
    """The second list from the lab's panel of one day: scored among all stocks, then the TOP of
    those trading enough, at most 3 a sector, as in the replay."""
    from barstore.lab.increment import side_score, top_n
    score = side_score(today, signals, "short")
    q = today[today["dollar_volume"] >= BIGGER_DOLLAR_VOLUME]
    out = q.loc[top_n(q, score[q.index], q["sector"])].assign(strength=score)
    return out.sort_values(["strength", "ticker"], ascending=[False, True]).head(TOP).reset_index(drop=True)


def record(log: pd.DataFrame, track: str, focus: dict, now: dt.datetime, next_session: str) -> pd.DataFrame:
    """The log with this list added once; unchanged when it is known already or too late."""
    as_of = focus.get("as_of")
    if not as_of or as_of in set(log.loc[log["track"] == track, "as_of"]) or not in_time(as_of, now, next_session):
        return log
    new = pd.DataFrame([{"track": track, "as_of": as_of, "ticker": x["ticker"], "name": x["name"], "rank": int(x["rank"]),
                         "strength": float(x["strength"]), "ref_close": float(x["close"]),
                         "recorded_at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds")}
                        for x in focus["leads"]], columns=COLUMNS)
    return new if log.empty else pd.concat([log, new], ignore_index=True)


def trades(log: pd.DataFrame, bars: dict[str, pd.DataFrame], spy: pd.DataFrame) -> list[dict]:
    """Every logged trade with its result so far. `bars` and `spy`: adjusted open/high/close by date.
    status: waiting (its session has not traded), open, closed, or no_fill (it did not trade at the
    open it needed). A short's gain is entry / exit in its favour: +0.10 is 10% made."""
    out = []
    for r in log.to_dict("records"):
        days = [d for d in spy.index if d > r["as_of"]]
        x = follow(bars.get(r["ticker"]), days, -1, HOLD, market=spy)
        out.append({k: r[k] for k in ("track", "as_of", "ticker", "name", "rank")} | {k: x[k] for k in ("status", "days", "exit_date", "entry", "last", "ret", "worst")}
                   | {"entry_date": days[0] if x["entry"] else None, "vs_spy": x["vs_market"]})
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
    """The page: per list, trades newest first and totals for all and for the names marked shortable."""
    rows = [{**r, "can_short": borrow.get(f"{r['as_of']}|{r['ticker']}")} for r in rows]
    tracks = []
    for key, t in TRACKS.items():
        mine = [r for r in rows if r["track"] == key]
        checked = [r for r in mine if r["can_short"] is not None]
        yes = [r for r in checked if r["can_short"]]
        tracks.append({"key": key, **t, "lists": len({r["as_of"] for r in mine if r["status"] != "waiting"}), "totals": totals(mine),
                       "shortable": {"checked": len(checked), "yes": len(yes), "totals": totals(yes)},
                       "trades": sorted(mine, key=lambda r: (r["as_of"], -r["rank"]), reverse=True)})
    return {"stake": STAKE, "hold": HOLD, "lists_needed": FREEZE_SESSIONS, "tracks": tracks}


def stopped_return(opens, highs, closes, stop: float | None) -> float:
    """A short's gain from the first open to the last close, leaving at `stop` above the entry if the
    stock trades there first, or at the open when it opens beyond it."""
    x = walk(np.asarray(opens, float), np.asarray(highs, float), np.asarray(closes, float), np.asarray(closes, float), -1, len(closes) - 1, None if stop is None else opens[0] * (1 + stop))
    return 1 - x.price / opens[0]
