"""Statistics, combo selection and the verdict (spec: Evaluation).

Train = sessions up to 2024-12-31 (combo selection only); test = 2025 onward (verdict).
The t is on day-aggregated returns: trades on one day share the market's move, so each
day contributes one observation (its mean trade return).

Baseline = the signal's unconditional twin: the same ticker, side, entry bar and planned
exit (bar or next close) taken on EVERY session of the same period. A strategy that only
harvests a time-of-day drift (e.g. "long into the close") shows no edge over it.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

TRAIN_END = dt.date(2024, 12, 31)
MIN_DAYS = 60
PASS_T = 3.0
MIN_HALVES_POS = 3

COLS = ["ticker", "day", "entry_m", "plan_exit", "exit_m", "next_close", "side", "entry_px",
        "stop", "target", "exit_px", "reason", "ret", "r"]


def trades_frame(trades) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=COLS)
    return pd.DataFrame([{c: getattr(t, c) for c in COLS} for t in trades])


def period_of(days: pd.Series) -> pd.Series:
    return pd.Series(np.where(pd.Series(days).map(lambda d: d <= TRAIN_END), "train", "test"),
                     index=pd.Series(days).index)


def half_of(d: dt.date) -> str:
    return f"{d.year}H{1 if d.month <= 6 else 2}"


def day_t(df: pd.DataFrame) -> float:
    daily = df.groupby("day")["ret"].mean()
    n = len(daily)
    if n < 2:
        return float("nan")
    sd = daily.std(ddof=1)
    return float(daily.mean() / (sd / math.sqrt(n))) if sd > 0 else float("nan")


class Baseline:
    """Mean same-direction return of (ticker, entry bar → planned exit) over a period."""

    def __init__(self, U: dict):
        self.U = U
        self.cache: dict = {}
        self.masks: dict = {}

    def _mask(self, ticker, period):
        if (ticker, period) not in self.masks:
            days = self.U[ticker].days
            self.masks[(ticker, period)] = np.array([(d <= TRAIN_END) == (period == "train") for d in days])
        return self.masks[(ticker, period)]

    def mean(self, ticker, e, x, next_close, period) -> float:
        key = (ticker, e, x, next_close, period)
        if key not in self.cache:
            S = self.U[ticker]
            mask = self._mask(ticker, period)
            ref = S.next_close[mask] if next_close else S.C[mask, x]
            with np.errstate(invalid="ignore", divide="ignore"):
                self.cache[key] = float(np.nanmean(ref / S.O[mask, e] - 1.0)) if mask.any() else 0.0
        return self.cache[key]

    def per_trade(self, df: pd.DataFrame) -> np.ndarray:
        return np.array([r.side * self.mean(r.ticker, r.entry_m, r.plan_exit, bool(r.next_close), r.period)
                         for r in df.itertuples()])


def stats(df: pd.DataFrame, n_sessions: int, spy_up: dict) -> dict:
    """Summary of one combo's trades in one period. `n_sessions`: trading days in it."""
    if df.empty:
        return dict(trades=0, days=0, per_day=0.0, bps=float("nan"), win=float("nan"),
                    t=float("nan"), r=float("nan"), up=float("nan"), down=float("nan"),
                    halves={}, halves_pos=0, halves_n=0, edge=float("nan"))
    daily = df.groupby("day")["ret"].mean()
    up_days = daily[[bool(spy_up.get(d, False)) for d in daily.index]]
    dn_days = daily[[d in spy_up and not spy_up[d] for d in daily.index]]
    halves = daily.groupby([half_of(d) for d in daily.index]).mean().to_dict()
    return dict(trades=len(df), days=int(daily.size), per_day=len(df) / max(n_sessions, 1),
                bps=float(df["ret"].mean() * 1e4), win=float((df["ret"] > 0).mean()),
                t=day_t(df), r=float(df["r"].mean()) if df["r"].notna().any() else float("nan"),
                up=float(up_days.mean()) if len(up_days) else float("nan"),
                down=float(dn_days.mean()) if len(dn_days) else float("nan"),
                halves=halves, halves_pos=int(sum(v > 0 for v in halves.values())),
                halves_n=len(halves),
                edge=float((df["ret"] - df["baseline"]).mean()) if "baseline" in df else float("nan"))


def passes(st: dict) -> bool:
    def ok(v, f):
        return v is not None and not (isinstance(v, float) and math.isnan(v)) and f(v)
    return (ok(st.get("t"), lambda v: v >= PASS_T) and ok(st.get("up"), lambda v: v > 0)
            and ok(st.get("down"), lambda v: v > 0)
            and ok(st.get("halves_pos"), lambda v: v >= MIN_HALVES_POS)
            and ok(st.get("edge"), lambda v: v > 0))


def select(train: list[dict]) -> int | None:
    """Index of the combo with the highest train t among those with >= MIN_DAYS days."""
    best, best_t = None, -math.inf
    for i, st in enumerate(train):
        t = st.get("t")
        if st.get("days", 0) >= MIN_DAYS and t is not None and not math.isnan(t) and t > best_t:
            best, best_t = i, t
    return best
