"""Threshold calibration against history — measure outcomes, don't assume them.

Every threshold in the setups is a conventional trading number I chose. This module
replaces judgement with measurement: build a panel of metrics through history, attach
the forward return at each bucket's horizon, and report what actually happened to names
passing each candidate threshold.

The metric here is EXPECTANCY in R-multiples, which is the language a trading desk uses
for discrete setups:

    expectancy = win_rate * avg_win_R - loss_rate * avg_loss_R

An R-multiple normalises by the trade's own risk, so a 2% gain on a tight stop and a 6%
gain on a wide one are comparable. Raw average return is not, which is why hit rate
alone is a misleading way to judge a setup.

Two honesty constraints are enforced rather than documented:

* Forward returns are computed from bars STRICTLY AFTER the observation date, entering
  at the next open. Using the same day's close as both signal and entry is the classic
  lookahead that makes any rule look profitable.
* Overlapping observations are not independent. 1,900 names on one date is closer to one
  observation than to 1,900, so `n_dates` is reported alongside `n` and should be the
  number you judge significance by.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def _g(df: pd.DataFrame, col: str):
    return df.groupby("ticker", sort=False)[col]


def build_panel(bars: pd.DataFrame, min_bars: int = 260) -> pd.DataFrame:
    """A per-(ticker, date) panel of the metrics the short-horizon setups gate on.

    Vectorised with grouped rolling operations. Recomputing the per-ticker metric loop
    at every historical date would take hours; this takes seconds and yields the same
    values, so calibration can sweep thresholds over years rather than samples.
    """
    df = bars.sort_values(["ticker", "date"]).copy()
    counts = df.groupby("ticker")["date"].transform("size")
    df = df[counts >= min_bars]
    if df.empty:
        return df

    for c in ("open", "high", "low", "close", "volume"):
        df[c] = df[c].astype("float64")

    # trend
    df["ma50"] = _g(df, "close").transform(lambda s: s.rolling(50).mean())
    df["ma200"] = _g(df, "close").transform(lambda s: s.rolling(200).mean())
    df["ma_cross"] = df["ma50"] / df["ma200"] - 1.0

    # volatility — ATR as a fraction of price, the unit every threshold is expressed in
    prev_close = _g(df, "close").shift(1)
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - prev_close).abs(),
                    (df["low"] - prev_close).abs()], axis=1).max(axis=1)
    df["_tr"] = tr
    df["atr"] = _g(df, "_tr").transform(lambda s: s.rolling(14).mean())
    df["atr_pct"] = df["atr"] / df["close"]

    # short-horizon returns
    for w in (1, 2, 3, 5, 10):
        df[f"ret_{w}d"] = df["close"] / _g(df, "close").shift(w) - 1.0

    # oscillator
    delta = _g(df, "close").diff()
    gain = _g(df.assign(_g1=delta.clip(lower=0)), "_g1").transform(lambda s: s.rolling(14).mean())
    loss = _g(df.assign(_l1=(-delta).clip(lower=0)), "_l1").transform(lambda s: s.rolling(14).mean())
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - 100 / (1 + rs)

    # one-bar structure
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    df["clv"] = 2 * (df["close"] - df["low"]) / rng - 1.0

    # pullback / compression
    df["high_20"] = _g(df, "close").transform(lambda s: s.rolling(20).max())
    df["pullback_20d"] = df["close"] / df["high_20"] - 1.0
    df["swing_low_10"] = _g(df, "low").transform(lambda s: s.rolling(10).min())
    nrng = (df["high"] - df["low"]) / df["close"]
    df["_nrng"] = nrng
    df["range_contraction"] = (_g(df, "_nrng").transform(lambda s: s.rolling(5).mean())
                               / _g(df, "_nrng").transform(lambda s: s.rolling(20).mean()))
    df["volume_dryup"] = (_g(df, "volume").transform(lambda s: s.rolling(5).mean())
                          / _g(df, "volume").transform(lambda s: s.rolling(20).mean()))

    df["pct_52w"] = _g(df, "close").transform(
        lambda s: s.rolling(252).apply(lambda w: (w[-1] - w.min()) / (w.max() - w.min())
                                       if w.max() > w.min() else 0.5, raw=True))
    return df.drop(columns=["_tr", "_nrng"])


def attach_forward_returns(panel: pd.DataFrame, horizons=(1, 3, 5, 10, 21, 63)) -> pd.DataFrame:
    """Forward return entering at the NEXT open and exiting `h` bars later.

    Entering at the next open rather than the signal-day close is what keeps this
    honest: the signal is only knowable after the close, so the close is not a
    tradeable entry price.
    """
    df = panel.sort_values(["ticker", "date"]).copy()
    entry = _g(df, "open").shift(-1)
    df["entry_px"] = entry
    for h in horizons:
        exit_px = _g(df, "close").shift(-h)
        df[f"fwd_{h}d"] = exit_px / entry - 1.0
    return df


@dataclass
class SweepRow:
    threshold: float
    n: int
    n_dates: int
    hit_rate: float
    avg_return: float
    avg_R: float          # winsorised — see evaluate()
    median_R: float
    expectancy_R: float


def evaluate(sample: pd.DataFrame, fwd_col: str, stop_atr: float) -> SweepRow | None:
    """Outcome statistics for one set of observations, in R-multiples.

    R normalises by each trade's own risk (`stop_atr` x ATR%), so names of different
    volatility are comparable — a 3% move on a 1%-ATR name is a very different trade
    from 3% on a 6%-ATR name, and raw average return hides that completely.
    """
    s = sample.dropna(subset=[fwd_col, "atr_pct"])
    s = s[s["atr_pct"] > 0]
    if s.empty:
        return None
    risk = stop_atr * s["atr_pct"]
    r_mult = s[fwd_col] / risk
    # R-multiples are violently fat-tailed: a quiet name with a 2%-wide stop that moves
    # 60% produces a 30R observation, and a handful of those dominate any mean. The
    # first run of this harness reported a baseline avgR of +2.7 and a "gate" that
    # improved it to +4.9 purely by admitting more outliers. Winsorise, and report the
    # median alongside, so a threshold cannot look good by catching one lottery ticket.
    lo, hi = r_mult.quantile(0.01), r_mult.quantile(0.99)
    r_mult = r_mult.clip(lo, hi)
    wins = r_mult[r_mult > 0]
    losses = r_mult[r_mult <= 0]
    hit = len(wins) / len(r_mult)
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(-losses.mean()) if len(losses) else 0.0
    return SweepRow(
        threshold=float("nan"), n=len(s), n_dates=int(s["date"].nunique()),
        hit_rate=hit, avg_return=float(s[fwd_col].mean()),
        avg_R=float(r_mult.mean()), median_R=float(r_mult.median()),
        expectancy_R=hit * avg_win - (1 - hit) * avg_loss,
    )


def sweep(panel: pd.DataFrame, base_mask: pd.Series, metric: str,
          thresholds, comparison: str, fwd_col: str,
          stop_atr: float) -> list[SweepRow]:
    """Vary one threshold while holding every other gate fixed, and report outcomes.

    One variable at a time: sweeping several together fits noise, and with a handful of
    independent dates there is not enough signal to support a joint fit.
    """
    out = []
    for t in thresholds:
        m = (panel[metric] <= t) if comparison == "le" else (panel[metric] >= t)
        row = evaluate(panel[base_mask & m], fwd_col, stop_atr)
        if row is not None:
            row.threshold = float(t)
            out.append(row)
    return out


def baseline(panel: pd.DataFrame, fwd_col: str, stop_atr: float) -> SweepRow | None:
    """The whole universe over the same window — the bar any setup must clear.

    A setup with a 55% hit rate means nothing if the universe also returns 55%.
    """
    return evaluate(panel, fwd_col, stop_atr)
