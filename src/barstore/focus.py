"""The one list: the day's few strongest tested shorts, and what that exact rule has done.

Rule, frozen for FREEZE_SESSIONS sessions from FROZEN_FROM so the record means something: the
all-stock lab shorts held 5 sessions (bucket 3), the TOP strongest, one row each. The record
replays the rule over the lead journal; days before FROZEN_FROM are marked `replayed`, because the
rule was chosen after seeing them.

Returns are what a reader could have had: enter at the open after the list is published, leave at
the close HOLD sessions after the list's date. Signs are in the trade's direction, so a falling
stock is a positive number.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

SOURCE, BUCKET, SIDE = "lab", 3, "short"
TOP, HOLD = 10, 5
FROZEN_FROM = "2026-12-28"
FREEZE_SESSIONS = 60


def pick(leads: pd.DataFrame) -> pd.DataFrame:
    """The TOP strongest leads of each `as_of` date that follow the rule."""
    side = leads["side"] if "side" in leads.columns else leads["direction"]
    x = leads[(leads["source"] == SOURCE) & (leads["bucket"] == BUCKET) & (side == SIDE)]
    return x.sort_values(["as_of", "strength", "ticker"], ascending=[True, False, True], kind="stable") \
        .drop_duplicates(["as_of", "ticker"]).groupby("as_of", sort=False).head(TOP).reset_index(drop=True)


def results(picks: pd.DataFrame, opens: pd.DataFrame, closes: pd.DataFrame, bench: str = "SPY") -> pd.DataFrame:
    """One row per pick with its result so far. `opens` / `closes`: adjusted, dates x tickers,
    including `bench`. `days` counts sessions held, up to HOLD; `done` once it is HOLD."""
    days = list(closes.index)
    rows = []
    for d, t in zip(picks["as_of"], picks["ticker"]):
        if d not in days or t not in closes.columns:
            continue
        i = days.index(d)
        j = min(i + HOLD, len(days) - 1)
        if j <= i:
            continue
        entry, last = opens[t].iloc[i + 1], closes[t].iloc[j]
        if not (entry > 0 and last > 0):
            continue
        spy = closes[bench].iloc[j] / opens[bench].iloc[i + 1] - 1
        move = last / entry - 1
        rows.append({"as_of": d, "ticker": t, "days": j - i, "done": j - i == HOLD,
                     "ret": -move, "vs_spy": spy - move})
    return pd.DataFrame(rows, columns=["as_of", "ticker", "days", "done", "ret", "vs_spy"])


def summary(r: pd.DataFrame) -> dict:
    """Finished picks only."""
    r = r[r["done"]]
    if r.empty:
        return {"n": 0, "lists": 0}
    by_day = r.groupby("as_of")["vs_spy"].mean()
    return {"n": int(len(r)), "lists": int(len(by_day)), "lists_won": int((by_day > 0).sum()),
            "ret": float(r["ret"].mean()), "vs_spy": float(r["vs_spy"].mean()),
            "vs_spy_median": float(r["vs_spy"].median()), "win": float((r["ret"] > 0).mean()),
            "beat": float((r["vs_spy"] > 0).mean()), "worst": float(r["ret"].min()),
            "first": str(r["as_of"].min()), "last": str(r["as_of"].max())}


def reasons(ticker: str, closes: pd.DataFrame, signals: str | list) -> list[str]:
    """Why it is on the list, in plain words, biggest move first."""
    c = closes[ticker].dropna()
    moves = [(n, float(c.iloc[-1] / c.iloc[-1 - n] - 1)) for n in (1, 5, 10) if len(c) > n]
    out = [f"up {m:.0%} in {n} {'session' if n == 1 else 'sessions'}"
           for n, m in sorted(moves, key=lambda x: -x[1]) if m >= 0.03][:2]
    sig = json.loads(signals) if isinstance(signals, str) and signals else (signals or [])
    top = {s["signal"] for s in sig if s.get("percentile") is not None and s["percentile"] <= 0.10}
    if "earnings_surprise" in top or "beat_streak" in top:
        out.append("weak earnings against estimates")
    if "return_skew" in top or "max_daily_return" in top:
        out.append("jumpy, lottery-like price")
    if "mfi_reversal" in top:
        out.append("heavy recent buying")
    return out or ["ranks high on the tested short signals"]


def buy_reasons(closes: pd.Series, ranks: dict[str, float]) -> list[str]:
    """Why a stock is on the buy list, biggest fall first. `ranks`: signal -> percentile, 1 best."""
    c = closes.dropna()
    moves = [(n, float(c.iloc[-1] / c.iloc[-1 - n] - 1)) for n in (1, 5, 10) if len(c) > n]
    out = [f"down {-m:.0%} in {n} {'session' if n == 1 else 'sessions'}"
           for n, m in sorted(moves, key=lambda x: x[1]) if m <= -0.03][:2]
    if ranks.get("earnings_surprise", 0) >= 0.90:
        out.append("strong earnings against estimates")
    if ranks.get("return_skew", 0) >= 0.90:
        out.append("no history of wild jumps")
    if ranks.get("mfi_reversal", 0) >= 0.90:
        out.append("heavy recent selling")
    return out or ["ranks high on the mix of signals"]


def build(playbook: pd.DataFrame, journal: pd.DataFrame, opens: pd.DataFrame, closes: pd.DataFrame,
          names: dict | None = None, upcoming: dict | None = None) -> dict:
    """The page's data. `upcoming`: ticker -> next report date."""
    today = pick(playbook)
    as_of = str(today["as_of"].max()) if len(today) else None
    lead_days = [str(d) for d in closes.index]
    also = playbook[(playbook["source"] == SOURCE) & (playbook["side"] == SIDE) & (playbook["bucket"] != BUCKET)]
    rows = []
    for n, r in enumerate(today.to_dict("records"), 1):
        t = r["ticker"]
        past = closes[t].dropna().tail(30) if t in closes.columns else pd.Series(dtype=float)
        rows.append({
            "rank": n, "ticker": t, "name": (names or {}).get(t) or t, "sector": r.get("sector") or None,
            "market_cap": _num(r.get("market_cap")), "strength": _num(r["strength"]),
            "close": _num(r["entry"]), "stop": _num(r["stop"]), "target": _num(r["target"]),
            "dollar_volume": _num(r.get("dollar_volume")),
            "why": reasons(t, closes, r.get("signals")) if len(past) else [],
            "also": sorted(set(also.loc[also["ticker"] == t, "bucket"].astype(int))),
            "report_date": _soon((upcoming or {}).get(t), as_of), "chart": [round(float(v), 4) for v in past]})
    done = results(pick(journal), opens, closes)
    live = done[done["as_of"] >= FROZEN_FROM]
    used = sum(d >= FROZEN_FROM for d in lead_days)
    latest = done[~done["done"]]
    return {"as_of": as_of, "hold": HOLD, "top": TOP, "leads": rows,
            "record": {"live": summary(live), "replayed": summary(done[done["as_of"] < FROZEN_FROM]),
                       "open": int(len(latest)), "frozen_from": FROZEN_FROM,
                       "sessions_used": min(used, FREEZE_SESSIONS), "sessions": FREEZE_SESSIONS},
            "days": [{"as_of": d, "n": int(len(g)), "vs_spy": float(g["vs_spy"].mean()),
                      "ret": float(g["ret"].mean()), "done": bool(g["done"].all())}
                     for d, g in done.groupby("as_of")]}


def _soon(report: str | None, as_of: str, days: int = 9) -> str | None:
    """A report date only when it can land inside the hold (5 sessions, about 9 calendar days)."""
    return report if report and (pd.Timestamp(report) - pd.Timestamp(as_of)).days <= days else None


def _num(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) and x != 0 else None
