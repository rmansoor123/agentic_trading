"""The morning plan: at most three buys and three shorts for the next open, and what became of every earlier pick.
Rules: docs/superpowers/specs/2026-12-29-morning-plan-design.md. No real money, no orders."""
from __future__ import annotations

import datetime as dt

import pandas as pd

from barstore import market_calendar

from barstore.lab.engine import follow

TOP, MIN_DOLLARS = 3, 20e6
HOLD = {"buy": 10, "short": 5}
STOP_ATR, TARGET_ATR, SHORT_STOP = 2.0, 3.0, 0.20
PINNED = 0.006
FELL = 0.10                 # a short already down this much before the open has had its move
COLUMNS = ["as_of", "side", "ticker", "name", "source", "stop", "target", "recorded_at"]     # stop, target: fractions of the entry


def sessions_after(as_of: str, n: int) -> str:
    """The date of the n-th trading day after `as_of`."""
    d = dt.date.fromisoformat(as_of)
    while n:
        d += dt.timedelta(days=1)
        n -= market_calendar.is_trading_day(d)
    return d.isoformat()


def choose(side: str, candidates: list[dict], other_side: set[str], as_of: str, takeover=lambda c: False) -> tuple[list[dict], list[dict]]:
    """(the first TOP candidates that pass, those passed over before the list was full with the reason). `candidates` in order of
    preference: ticker, industry, dollar_volume, report_date. `takeover` is asked last: it may need the news."""
    out, left, used = [], [], set()
    last = sessions_after(as_of, HOLD[side])
    for c in candidates:
        if len(out) == TOP:
            break
        ind, rep = c.get("industry"), c.get("report_date")
        why = ("on both the buy and the short list" if c["ticker"] in other_side else
               "trades too little" if not (c.get("dollar_volume") or 0) >= MIN_DOLLARS else
               "reports earnings before the exit" if rep and as_of < rep <= last else
               "same industry as a stronger pick" if ind and ind in used else
               "is being taken over" if takeover(c) else None)
        if why:
            left.append({"ticker": c["ticker"], "side": side, "why": why})
            continue
        used.add(ind)
        out.append(c)
    return out, left


def pinned(closes) -> bool:
    """Ten sessions without a move of PINNED or more: the price is held in place, nearly always by an agreed takeover, so nothing is left to gain."""
    c = [float(x) for x in closes if x == x][-11:]
    return len(c) == 11 and max(abs(b / a - 1) for a, b in zip(c, c[1:])) < PINNED


def levels(side: str, close: float, atr: float | None) -> tuple[float | None, float | None]:
    """(stop, target) as fractions of the entry price."""
    if side == "short":
        return SHORT_STOP, None
    return (-STOP_ATR * atr / close, TARGET_ATR * atr / close) if atr and atr > 0 else (None, None)


def advice(side: str, move: float, stop: float | None, target: float | None) -> str | None:
    """Why not to enter at a price `move` away from the last close, or None."""
    if side == "buy":
        if stop is not None and move <= stop:
            return "already below the stop"
        if target is not None and move >= target / 2:
            return "already halfway to the target"
    elif move >= SHORT_STOP:
        return "up too much before the open"
    elif move <= -FELL:
        return "already fell before the open"
    return None


def trades(log: pd.DataFrame, bars: dict[str, pd.DataFrame], spy: pd.DataFrame, holds: dict[str, int] = HOLD) -> list[dict]:
    """Every pick with its result so far. `bars` and `spy`: adjusted open/high/low/close by date. status: waiting, open, closed, no_fill."""
    out = []
    for r in log.to_dict("records"):
        sign, days, b = 1 if r["side"] == "buy" else -1, [d for d in spy.index if d > r["as_of"]], bars.get(r["ticker"])
        entry = float(b.loc[days[0], "open"]) if days and b is not None and days[0] in b.index else None
        stop, target = (entry * (1 + r[k]) if entry and pd.notna(r[k]) else None for k in ("stop", "target"))
        x = follow(b, days, sign, holds[r["side"]], stop, target, spy)
        out.append({k: r[k] for k in ("as_of", "side", "ticker", "name", "source")} | {k: x[k] for k in ("status", "days", "entry", "last", "exit_date", "how", "ret")} | {"vs_spy": x["vs_market"]})
    return out


def summary(rows: list[dict]) -> dict:
    """By side: how many closed, open and waiting, and the average of the closed (or, before any closed, the open)."""
    out = {}
    for side in HOLD:
        by = {s: [r for r in rows if r["side"] == side and r["status"] == s] for s in ("closed", "open", "waiting")}
        x = by["closed"] or by["open"]
        out[side] = {s: len(v) for s, v in by.items()} | ({"ret": sum(r["ret"] for r in x) / len(x), "vs_spy": sum(r["vs_spy"] for r in x) / len(x), "win": sum(r["ret"] > 0 for r in x) / len(x)} if x else {})
    return out
