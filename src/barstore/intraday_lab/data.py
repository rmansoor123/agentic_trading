"""Per-ticker regular-session arrays from the 1-minute research history.

`data/intraday_hist/<T>.parquet` holds EODHD 1-minute bars labelled by their start minute
in UTC epoch seconds, pre/post market included, NOT split-adjusted. This module turns one
ticker's file into day × minute arrays of the regular session (09:30-15:59 ET, 390 bars),
converting to America/New_York so summer and winter both put 09:30 at bar 0.

Hygiene: a day is kept with >= MIN_BARS regular bars and a 09:30 bar (drops half-days and
broken days); missing minutes carry the last close forward with zero volume. Previous
close and ATR are computed over every session (half-days included) before that filter.
Prices before a split's ex-date are divided by the split ratio and volume multiplied.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

ET = "America/New_York"
N_BARS = 390
MIN_BARS = 300
PREMARKET_START = -330            # 04:00 ET in minutes from 09:30
ATR_DAYS = 14
VOL_DAYS = 20


@dataclass
class Sessions:
    ticker: str
    days: np.ndarray              # datetime.date per kept session
    O: np.ndarray                 # (days, 390)
    H: np.ndarray
    L: np.ndarray
    C: np.ndarray
    V: np.ndarray
    prev_close: np.ndarray        # prior session's last regular close
    prev_prev_close: np.ndarray
    next_close: np.ndarray        # next kept session's close (NaN on the last)
    atr: np.ndarray               # ATR14 from sessions strictly before this day
    atr_prev: np.ndarray          # ATR14 from sessions strictly before the prior day
    pm_vol: np.ndarray            # pre-market volume 04:00-09:29
    cumV: np.ndarray              # cumulative regular volume by minute
    base_cumV: np.ndarray         # mean cumV at each minute over the prior 20 kept days
    vwap: np.ndarray

    @property
    def close(self) -> np.ndarray:
        return self.C[:, -1]

    def index(self) -> dict:
        return {d: i for i, d in enumerate(self.days)}

    @classmethod
    def from_arrays(cls, ticker, days, O, H, L, C, V, prev_close=None, pm_vol=None,
                    atr=None, atr_prev=None, prev_prev_close=None) -> "Sessions":
        """Build from already-clean arrays (tests, and the end of build_sessions)."""
        n = len(days)
        nan = np.full(n, np.nan)
        cumV = np.cumsum(V, axis=1)
        tp = (H + L + C) / 3.0
        with np.errstate(invalid="ignore", divide="ignore"):
            vwap = np.where(cumV > 0, np.cumsum(tp * V, axis=1) / cumV, C)
        cs = np.cumsum(cumV, axis=0)
        base = np.full_like(cumV, np.nan)
        if n > VOL_DAYS:
            base[VOL_DAYS:] = (cs[VOL_DAYS - 1:-1] - np.vstack([np.zeros((1, cumV.shape[1])),
                                                                cs[:-VOL_DAYS - 1]])) / VOL_DAYS
        if prev_close is None:
            prev_close = np.concatenate([[np.nan], C[:-1, -1]])
        next_close = np.concatenate([C[1:, -1], [np.nan]])
        return cls(ticker, np.asarray(days, dtype=object), O, H, L, C, V,
                   np.asarray(prev_close, float),
                   nan.copy() if prev_prev_close is None else prev_prev_close,
                   next_close,
                   nan.copy() if atr is None else atr,
                   nan.copy() if atr_prev is None else atr_prev,
                   np.zeros(n) if pm_vol is None else pm_vol,
                   cumV, base, vwap)


def build_sessions(ticker: str, bars: pd.DataFrame, splits: list[tuple[dt.date, float]]) -> Sessions:
    """`bars`: timestamp (UTC epoch s, bar start), open, high, low, close, volume."""
    t = pd.to_datetime(bars["timestamp"], unit="s", utc=True).dt.tz_convert(ET)
    day = t.dt.date.to_numpy()
    minute = (t.dt.hour * 60 + t.dt.minute - 570).to_numpy()
    px = {c: bars[c].to_numpy(float).copy() for c in ("open", "high", "low", "close")}
    vol = bars["volume"].to_numpy(float).copy()
    for ex, ratio in splits:
        m = day < ex
        for c in px:
            px[c][m] /= ratio
        vol[m] *= ratio

    pm = (minute >= PREMARKET_START) & (minute < 0)
    pm_vol = pd.Series(vol[pm]).groupby(day[pm]).sum()

    reg = (minute >= 0) & (minute < N_BARS)
    all_days = np.array(sorted(set(day[reg])), dtype=object)
    di = {d: i for i, d in enumerate(all_days)}
    rows = np.array([di[d] for d in day[reg]], dtype=int)
    cols = minute[reg].astype(int)
    shape = (len(all_days), N_BARS)
    A = {c: np.full(shape, np.nan) for c in ("open", "high", "low", "close")}
    for c in A:
        A[c][rows, cols] = px[c][reg]
    V = np.zeros(shape)
    V[rows, cols] = np.nan_to_num(vol[reg])
    present = ~np.isnan(A["close"])
    count = present.sum(axis=1)
    has_open = present[:, 0]

    C = pd.DataFrame(A["close"]).ffill(axis=1).to_numpy()
    O = np.where(present, A["open"], C)
    H = np.where(present, A["high"], C)
    L = np.where(present, A["low"], C)

    # daily series over every session (half-days included), then shifted
    d_close = C[:, -1]
    d_high = np.nanmax(H, axis=1)
    d_low = np.nanmin(L, axis=1)
    prev_close = np.concatenate([[np.nan], d_close[:-1]])
    prev_prev = np.concatenate([[np.nan, np.nan], d_close[:-2]])[:len(d_close)]
    tr = np.fmax(d_high, prev_close) - np.fmin(d_low, prev_close)
    tr_s = pd.Series(tr)
    atr_incl = tr_s.rolling(ATR_DAYS, min_periods=ATR_DAYS).mean()   # through this day
    atr = atr_incl.shift(1).to_numpy()                                # strictly before
    atr_prev = atr_incl.shift(2).to_numpy()

    keep = (count >= MIN_BARS) & has_open
    days = all_days[keep]
    pmv = np.array([float(pm_vol.get(d, 0.0)) for d in days])
    return Sessions.from_arrays(ticker, days, O[keep], H[keep], L[keep], C[keep], V[keep],
                                prev_close=prev_close[keep], pm_vol=pmv, atr=atr[keep],
                                atr_prev=atr_prev[keep], prev_prev_close=prev_prev[keep])


def load_splits(data_dir: str) -> dict[str, list[tuple[dt.date, float]]]:
    path = os.path.join(data_dir, "corporate_actions.parquet")
    if not os.path.exists(path):
        return {}
    ca = pd.read_parquet(path)
    ca = ca[ca["type"] == "split"]
    out: dict[str, list] = {}
    for r in ca.itertuples():
        out.setdefault(r.ticker, []).append((dt.date.fromisoformat(str(r.ex_date)[:10]), float(r.value)))
    return out


def load(data_dir: str, ticker: str, splits: dict | None = None) -> Sessions | None:
    path = os.path.join(data_dir, "intraday_hist", f"{ticker}.parquet")
    if not os.path.exists(path):
        return None
    bars = pd.read_parquet(path, columns=["timestamp", "open", "high", "low", "close", "volume"])
    if bars.empty:
        return None
    sp = (splits if splits is not None else load_splits(data_dir)).get(ticker, [])
    return build_sessions(ticker, bars, sp)


def watchlist(repo_root: str) -> list[dict]:
    with open(os.path.join(repo_root, "config", "live_watchlist.json")) as f:
        return json.load(f)["symbols"]
