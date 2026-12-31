"""Replay a book through history and score it.

A book decided at date t's close is entered at t+1's open and held to t+2's open, so the
return booked against date t is open(t+2) / open(t+1) - 1 for every stock and for SPY.
Nothing about t+1 or later is read when the weights are made.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.lab.engine import market_days

RET_CLIP = (-0.5, 1.0)          # unrecorded corporate actions, as in the industry indexes


def open_to_open(bars: pd.DataFrame, clip=RET_CLIP, sessions=None) -> pd.DataFrame:
    """date, ticker, ret: the return booked against `date` (next open to the open after). Days are market sessions: a stock that
    does not open is worth its last close, and the day it opens again brings the whole move."""
    days = market_days(bars["date"]) if sessions is None else sorted(sessions)
    b = bars.drop_duplicates(["ticker", "date"])
    o, c = (b.pivot(index="date", columns="ticker", values=k if k in b else "open").reindex(days).astype("float64") for k in ("open", "close"))
    alive = c.bfill().notna() & c.ffill().notna()
    worth = o.where(o > 0).fillna(c.ffill().shift(1)).where(alive)
    ret = worth.shift(-2) / worth.shift(-1) - 1.0
    if clip is not None:
        ret = ret.clip(*clip)
    return ret.rename_axis(index="date", columns="ticker").stack().rename("ret").reset_index()[["date", "ticker", "ret"]].dropna(subset=["ret"])


def spy_open_to_open(bench: pd.DataFrame) -> pd.Series:
    b = bench.drop_duplicates("date").sort_values("date").set_index("date")["open"].astype("float64")
    return (b.shift(-2) / b.shift(-1) - 1.0).dropna()


def book_returns(pos: pd.DataFrame, rets: pd.DataFrame, spy: pd.Series,
                 spy_weight: pd.Series | None) -> pd.DataFrame:
    """Daily long / short / hedge contribution and total. A position with no return
    that day (no next bars) earns 0. Dates with no positions are dropped."""
    p = pos.merge(rets, on=["date", "ticker"], how="left")
    p["pnl"] = p["weight"] * p["ret"].fillna(0.0)
    side = p.pivot_table(index="date", columns="side", values="pnl", aggfunc="sum").fillna(0.0)
    out = pd.DataFrame(index=side.index)
    out["long"] = side.get("long", 0.0)
    out["short"] = side.get("short", 0.0)
    sr = spy.reindex(out.index)
    hw = spy_weight.reindex(out.index).fillna(0.0) if spy_weight is not None else 0.0
    out["hedge"] = hw * sr.fillna(0.0)
    out["spy"] = sr
    out["total"] = out["long"] + out["short"] + out["hedge"]
    return out[sr.notna()]


def sector_pnl(pos: pd.DataFrame, rets: pd.DataFrame) -> pd.Series:
    p = pos.merge(rets, on=["date", "ticker"], how="left")
    return (p["weight"] * p["ret"].fillna(0.0)).groupby(p["sector"]).sum()


@dataclass
class Scorecard:
    days: int
    pos_days: float
    pos_weeks: float
    pos_months: float
    ann_return: float
    ann_vol: float
    sharpe: float
    worst_month: float
    longest_losing_streak: int
    up_mean: float
    down_mean: float
    net_beta: float
    passed: bool
    reasons: list[str]


PASS = {"pos_days": 0.55, "pos_months": 0.75, "sharpe": 1.5}


def _streak(x: pd.Series) -> int:
    best = cur = 0
    for v in x:
        cur = cur + 1 if v < 0 else 0
        best = max(best, cur)
    return best


def score(daily: pd.Series, spy: pd.Series, regime: pd.Series) -> Scorecard:
    d = daily.dropna().sort_index()
    idx = pd.to_datetime(d.index)
    weeks = d.groupby(idx.to_period("W")).sum()
    months = d.groupby(idx.to_period("M")).sum()
    mean, std = float(d.mean()), float(d.std())
    sharpe = mean / std * math.sqrt(252) if std > 0 else float("nan")
    s = spy.reindex(d.index)
    ok = s.notna()
    beta = float(np.polyfit(s[ok], d[ok], 1)[0]) if ok.sum() > 30 else float("nan")
    r = regime.reindex(d.index)
    up = float(d[r == "up"].mean()) if (r == "up").any() else float("nan")
    down = float(d[r == "down"].mean()) if (r == "down").any() else float("nan")
    pos_days = float((d > 0).mean())
    pos_months = float((months > 0).mean())
    reasons = []
    if not pos_days >= PASS["pos_days"]:
        reasons.append(f"positive days {pos_days:.1%} < 55%")
    if not pos_months >= PASS["pos_months"]:
        reasons.append(f"positive months {pos_months:.1%} < 75%")
    if not sharpe >= PASS["sharpe"]:
        reasons.append(f"Sharpe {sharpe:.2f} < 1.5")
    if not up > 0:
        reasons.append(f"up-market mean {up:+.4%}")
    if not down > 0:
        reasons.append(f"down-market mean {down:+.4%}")
    return Scorecard(days=len(d), pos_days=pos_days, pos_weeks=float((weeks > 0).mean()),
                     pos_months=pos_months, ann_return=mean * 252, ann_vol=std * math.sqrt(252),
                     sharpe=sharpe, worst_month=float(months.min()) if len(months) else float("nan"),
                     longest_losing_streak=_streak(d), up_mean=up, down_mean=down,
                     net_beta=beta, passed=not reasons, reasons=reasons)
