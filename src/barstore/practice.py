"""Practice trades: every name on a list, bought or sold short at the next open and closed at the
close HOLD sessions after the list. No real money, no orders. Three lists (TRACKS), all frozen:
`buys` turns the short score round among stocks trading $20M+ a day (not proven: it gained in every
period but did not reliably beat SPY, scripts/run_buy_list_study.py); `strongest` is the home page's
shorts (barstore.focus); `bigger` is the short score among stocks trading $20M+ a day.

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
TRACKS = {                                # past: 13-year replays, run_buy_list_study.py and run_stop_study.py
    "buys": {"side": "long", "proven": False, "label": "Buys",
             "rule": "The 10 strongest buys among stocks trading $20M or more a day: a sharp dip with good earnings",
             "past": {"vs_spy": 0.0013, "win": 0.52, "worst": -0.62, "worst_list": -0.30}},
    "strongest": {"side": "short", "proven": True, "label": "Shorts", "rule": "The 10 strongest shorts of any size",
                  "past": {"vs_spy": 0.0080, "win": 0.54, "worst": -8.60, "worst_list": -0.97}},
    "bigger": {"side": "short", "proven": True, "label": "Shorts, bigger names", "rule": "The 10 strongest shorts among stocks trading $20M or more a day",
               "past": {"vs_spy": 0.0073, "win": 0.52, "worst": -5.05, "worst_list": -0.54}},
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


def bigger(today: pd.DataFrame, signals: list, side: str = "short") -> pd.DataFrame:
    """A list from the lab's panel of one day: scored among all stocks, then the TOP of those
    trading enough, at most 3 a sector, as in the replays."""
    from barstore.lab.increment import side_score, top_n
    score = side_score(today, signals, side)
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
    """Every logged trade with its result so far. `bars` and `spy`: adjusted open/high/low/close by date.
    status: waiting (its session has not traded), open, closed, or no_fill (it did not trade at the
    open it needed). Results are in the trade's direction: +0.10 is 10% made, bought or short."""
    days = list(spy.index)
    out = []
    for r in log.to_dict("records"):
        row = {k: r[k] for k in ("track", "as_of", "ticker", "name", "rank")} | {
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
        long = TRACKS[r["track"]]["side"] == "long"
        ret = last / entry - 1 if long else 1 - last / entry
        market = float(spy.loc[after[-1], "close"] / spy.loc[after[0], "open"] - 1)
        closed = len(after) == HOLD
        row.update(status="closed" if closed else "open", days=len(after), entry_date=after[0], entry=entry,
                   exit_date=after[-1] if closed else None, last=last, ret=ret, vs_spy=ret - market if long else ret + market,
                   worst=min(0.0, float(b["low"].min()) / entry - 1 if long else 1 - float(b["high"].max()) / entry))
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
    entry = opens[0]
    if stop is not None:
        level = entry * (1 + stop)
        for i, (o, h) in enumerate(zip(opens, highs)):
            if h >= level:
                return 1 - (max(o, level) if i else level) / entry
    return 1 - closes[-1] / entry
