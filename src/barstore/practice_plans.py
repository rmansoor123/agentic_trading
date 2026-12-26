"""Practice trades for two unproven ideas, on both sides of the market. No real money, no orders. Rules fixed 2026-12-26,
exactly as they were tested; neither passed the lab's bar (docs/DECISIONS.md, 2026-12-25).

`dips`: buy a leading stock 5-15% off its high, in a strong industry, SPY above its 200-day average (lab.trade_plans "leader dip",
time plan). `pairs`: ETF pairs 2+ standard deviations apart, buy the laggard, short the leader, equal dollars (macro.relative).
Both enter at the next open and leave at the close HOLD sessions after the signal, with one open trade a stock or pair.

The log only grows, and a trade is written down before the session it trades in or not at all (as barstore.practice)."""
from __future__ import annotations

import datetime as dt

import pandas as pd

from barstore.practice import STAKE, in_time

HOLD = 10
STOP, TARGET = 2.0, 3.0                  # in average daily ranges: the "swing" plan, tested beside the plain 10-session exit
COLUMNS = ["track", "as_of", "buy", "short", "buy_name", "short_name", "recorded_at"]
TRACKS = {                                # past: data/lab/runs/2026-12-24_{trade_plans_gated,correlation_strategies}.json
    "dips": {"label": "Dip buys", "rule": "Buy leading stocks 5 to 15% off their 20-day high, in strong industries, while the S&P 500 is above its 200-day average",
             "past": {"since": 2014, "ret": 0.0094, "vs_spy": 0.0050, "win": 0.52, "worst": -0.83}},
    "pairs": {"label": "ETF pairs", "rule": "Two ETFs that normally move together have drifted apart: buy the one behind, short the one ahead, equal dollars",
              "past": {"since": 2006, "ret": 0.0001, "vs_spy": None, "win": 0.53, "worst": -0.36}},
}


def key(buy: str, short: str | None) -> frozenset:
    return frozenset(t for t in (buy, short) if isinstance(t, str) and t)


def details(hits: list[str], w: dict, atr: pd.Series, info: pd.DataFrame, reports: dict[str, str], as_of: str) -> list[dict]:
    """Today's dip buys for the home page, strongest six months first. `info` by ticker: name, industry, market_cap."""
    c = w["close"]
    money = (w["raw_close"] * w["volume"]).tail(20).mean()
    limit = (dt.date.fromisoformat(as_of) + dt.timedelta(days=16)).isoformat()      # 10 sessions and a holiday
    out = []
    for t in hits:
        x, px, a = c[t].dropna(), float(c[t].iloc[-1]), float(atr[t])
        half, off = px / float(c[t].iloc[-127]) - 1, px / float(c[t].tail(20).max()) - 1
        i = info.loc[t] if t in info.index else {}
        cap, ind = i.get("market_cap"), i.get("industry")
        out.append({"ticker": t, "name": str(i.get("name") or t).split(" - ")[0], "market_cap": float(cap) if pd.notna(cap) else None, "dollar_volume": float(money[t]),
                    "close": px, "stop": px - STOP * a if a > 0 else None, "target": px + TARGET * a if a > 0 else None, "half": half,
                    "why": [f"up {half:.0%} in 6 months", f"{-off:.0%} below its 20-day high", *([f"strong industry: {ind}"] if isinstance(ind, str) and ind else [])],
                    "report_date": r if (r := reports.get(t)) and r <= limit else None, "chart": [round(float(v), 4) for v in x.tail(30)]})
    return sorted(out, key=lambda r: -r["half"])


def record(log: pd.DataFrame, track: str, as_of: str, picks: list[dict], sessions: list[str], now: dt.datetime, next_session: str) -> pd.DataFrame:
    """The log with today's picks added once: nothing when it is too late, and nothing for a name or pair still in a trade.
    `sessions`: trading days up to `as_of`, ascending."""
    mine = log[log["track"] == track]
    if as_of in set(mine["as_of"]) or not in_time(as_of, now, next_session):
        return log
    recent = mine[mine["as_of"].isin(sessions[-HOLD:])]
    busy = {key(b, s) for b, s in zip(recent["buy"], recent["short"])}
    new = [{"track": track, "as_of": as_of, "buy": p["buy"], "short": p.get("short") or "", "buy_name": p["buy_name"], "short_name": p.get("short_name") or "",
            "recorded_at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds")} for p in picks if key(p["buy"], p.get("short")) not in busy]
    if not new:
        return log
    new = pd.DataFrame(new, columns=COLUMNS)
    return new if log.empty else pd.concat([log, new], ignore_index=True)


def _leg(b: pd.DataFrame | None, days: list[str], side: int) -> dict | None:
    b = b[b.index.isin(days)] if b is not None else None
    if b is None or days[0] not in b.index or not b.loc[days[0], "open"] > 0:
        return None
    entry, last = float(b.loc[days[0], "open"]), float(b["close"].iloc[-1])
    return {"entry": entry, "last": last, "ret": side * (last / entry - 1)}


def trades(log: pd.DataFrame, bars: dict[str, pd.DataFrame], spy: pd.DataFrame) -> list[dict]:
    """Every logged trade with its result so far (adjusted prices). A pair's gain is both legs added, on the stake put in each
    side; it needs both opens or it did not trade. status: waiting, open, closed or no_fill."""
    out = []
    for r in log.to_dict("records"):
        row = {k: r[k] for k in ("track", "as_of", "buy", "short", "buy_name", "short_name")} | {
            "status": "waiting", "days": 0, "exit_date": None, "legs": [], "ret": None, "vs_spy": None}
        out.append(row)
        days = [d for d in spy.index if d > r["as_of"]][:HOLD]
        if not days:
            continue
        legs = [_leg(bars.get(t), days, s) for t, s in ((r["buy"], 1), (r["short"], -1)) if t]
        if None in legs:
            row["status"] = "no_fill"
            continue
        ret = sum(x["ret"] for x in legs)
        market = float(spy.loc[days[-1], "close"] / spy.loc[days[0], "open"] - 1)
        closed = len(days) == HOLD
        row.update(status="closed" if closed else "open", days=len(days), exit_date=days[-1] if closed else None, legs=legs, ret=ret,
                   vs_spy=None if r["short"] else ret - market)      # a pair already has the market on both sides
    return out


def totals(rows: list[dict]) -> dict:
    by = {s: [r for r in rows if r["status"] == s] for s in ("closed", "open", "waiting", "no_fill")}
    out = {s: len(x) for s, x in by.items()} | {"open_dollars": STAKE * sum(r["ret"] for r in by["open"])}
    done = by["closed"]
    if done:
        n, vs = len(done), [r["vs_spy"] for r in done if r["vs_spy"] is not None]
        out |= {"dollars": STAKE * sum(r["ret"] for r in done), "ret": sum(r["ret"] for r in done) / n, "win": sum(r["ret"] > 0 for r in done) / n,
                "worst": min(r["ret"] for r in done), "vs_spy": sum(vs) / len(vs) if vs else None}
    return out


def view(rows: list[dict]) -> dict:
    tracks = []
    for k, t in TRACKS.items():
        mine = [r for r in rows if r["track"] == k]
        tracks.append({"key": k, **t, "totals": totals(mine), "trades": sorted(mine, key=lambda r: r["as_of"], reverse=True)})
    return {"stake": STAKE, "hold": HOLD, "tracks": tracks}
