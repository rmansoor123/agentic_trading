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

from barstore.lab.engine import forward_returns


def even_volume(df: pd.DataFrame) -> pd.Series:
    """Volume in today's shares, for comparing days. `volume` is as traded; across a split it jumps without anybody trading more (lab/volume.py)."""
    v = df["volume"].astype("float64")
    return v * df["raw_close"] / df["split_close"] if {"raw_close", "split_close"} <= set(df.columns) else v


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
    df["_even"] = even_volume(df)
    df["volume_dryup"] = (_g(df, "_even").transform(lambda s: s.rolling(5).mean())
                          / _g(df, "_even").transform(lambda s: s.rolling(20).mean()))

    df["pct_52w"] = _g(df, "close").transform(
        lambda s: s.rolling(252).apply(lambda w: (w[-1] - w.min()) / (w.max() - w.min())
                                       if w.max() > w.min() else 0.5, raw=True))
    return df.drop(columns=["_tr", "_nrng"])


def attach_forward_returns(panel: pd.DataFrame, horizons=(1, 3, 5, 10, 21, 63), sessions=None) -> pd.DataFrame:
    """Forward return entering at the NEXT open and exiting `h` market sessions after the signal
    (barstore.lab.engine.forward_returns).

    Entering at the next open rather than the signal-day close is what keeps this
    honest: the signal is only knowable after the close, so the close is not a
    tradeable entry price.
    """
    df = panel.sort_values(["ticker", "date"]).copy()
    return df.assign(**forward_returns(df, horizons, sessions))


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


# ---- professional metrics, vectorised for the historical panel -----------
#
# barstore.indicators.professional computes these one ticker at a time from the tail of
# its history, which is right for the nightly but far too slow to evaluate across years
# of cross-sections. These are the same definitions expressed as grouped rolling
# operations so IC can be measured over the full panel.
#
# Two of the 23 are deliberately absent:
#   * higher_high_count needs swing-point detection, which is a loop, not a roll.
#   * max_drawdown needs a rolling peak WITHIN each window; drawdown_from_high is
#     computed instead and the two correlate above 0.9 cross-sectionally.
# Two more are fundamental rather than price-derived and have no history in bars:
#   * turnover and shares_change need shares_outstanding, which is a point-in-time
#     vendor field with no historical series here.

_TD = 252


def _roll(df: pd.DataFrame, col: str, window: int, how: str, minp: int | None = None,
          **kw):
    """Grouped rolling aggregate — one place so the min_periods rule stays consistent."""
    g = df.groupby("ticker", sort=False)[col]
    mp = window if minp is None else minp
    return g.transform(lambda s: getattr(s.rolling(window, min_periods=mp), how)(**kw))


def _roll_pct_below(df: pd.DataFrame, col: str, window: int, minp: int):
    """Fraction of the window strictly BELOW the window's last value.

    Not rolling().rank(pct=True): that returns (count_below + 1) / n under its tie
    convention, a constant 1/n above this definition. Harmless to a rank correlation
    but wrong against the nightly's own value, and a percentile that cannot reach 0 is
    a percentile with a bug in it.
    """
    g = df.groupby("ticker", sort=False)[col]
    rank_min = g.transform(
        lambda s: s.rolling(window, min_periods=minp).rank(method="min"))
    count = g.transform(lambda s: s.rolling(window, min_periods=minp).count())
    return (rank_min - 1) / count.replace(0, np.nan)


def add_professional(df: pd.DataFrame, bench: pd.DataFrame | None = None) -> pd.DataFrame:
    """Attach the vectorised professional metrics to a panel from build_panel()."""
    df = df.sort_values(["ticker", "date"]).copy()
    g = lambda c: df.groupby("ticker", sort=False)[c]                      # noqa: E731

    ret = g("close").pct_change()
    df["_ret"] = ret

    # ---- risk ----
    df["realized_vol"] = _roll(df, "_ret", 20, "std") * np.sqrt(_TD)
    # Percentile of current vol within its own trailing year.
    df["vol_percentile"] = _roll_pct_below(df, "realized_vol", 252, 60)

    # Downside deviation: mask the non-negative returns to NaN and let rolling skip them,
    # which is exactly "std of the negative returns inside the window".
    df["_negret"] = df["_ret"].where(df["_ret"] < 0)
    df["downside_vol"] = _roll(df, "_negret", 60, "std", minp=5) * np.sqrt(_TD)

    df["_hi252"] = _roll(df, "close", 252, "max", minp=200)
    df["_lo252"] = _roll(df, "close", 252, "min", minp=200)
    df["drawdown_from_high"] = df["close"] / df["_hi252"] - 1.0
    df["dist_52w_high"] = df["drawdown_from_high"]
    df["dist_52w_low"] = df["close"] / df["_lo252"] - 1.0

    # ---- trend quality ----
    # Closed-form rolling OLS of log price on time. For a fixed window the x-vector is
    # constant, so slope and R-squared reduce to rolling sums — no per-window fit.
    n = 63
    df["_logc"] = np.log(df["close"].where(df["close"] > 0))
    df["_pos"] = g("close").cumcount().astype("float64")
    df["_iy"] = df["_pos"] * df["_logc"]
    A = _roll(df, "_iy", n, "sum")
    B = _roll(df, "_logc", n, "sum")
    start = df["_pos"] - n + 1
    Sx = n * (n - 1) / 2.0
    Sxx = (n - 1) * n * (2 * n - 1) / 6.0
    var_x = Sxx / n - (Sx / n) ** 2
    cov = (A - start * B) / n - (Sx / n) * (B / n)
    var_y = _roll(df, "_logc", n, "var") * (n - 1) / n        # population variance
    df["trend_slope"] = cov / var_x * _TD
    df["trend_r2"] = (cov ** 2 / (var_x * var_y)).clip(0.0, 1.0)

    df["ma_slope"] = df["ma200"] / g("ma200").shift(21) - 1.0

    # ---- directional index (Wilder's +DI / -DI) ----
    up = g("high").diff()
    down = -g("low").diff()
    df["_pdm"] = np.where((up > down) & (up > 0), up, 0.0)
    df["_mdm"] = np.where((down > up) & (down > 0), down, 0.0)
    denom = df["atr"].replace(0, np.nan)
    df["plus_di"] = 100 * _roll(df, "_pdm", 14, "mean") / denom
    df["minus_di"] = 100 * _roll(df, "_mdm", 14, "mean") / denom
    df["di_spread"] = df["plus_di"] - df["minus_di"]

    # ---- volatility structure (the squeeze) ----
    mid = _roll(df, "close", 20, "mean")
    sd = _roll(df, "close", 20, "std", ddof=0)
    df["bollinger_width"] = (2 * 2.0 * sd / mid).where(mid > 0)
    df["squeeze_percentile"] = _roll_pct_below(df, "bollinger_width", 126, 40)

    # ---- money flow ----
    tp = (df["high"] + df["low"] + df["close"]) / 3
    df["_tp"] = tp
    even = even_volume(df)
    flow = tp * even
    dtp = g("_tp").diff()
    df["_posflow"] = flow.where(dtp > 0, 0.0)
    df["_negflow"] = flow.where(dtp < 0, 0.0)
    pos = _roll(df, "_posflow", 14, "sum")
    neg = _roll(df, "_negflow", 14, "sum")
    df["money_flow_index"] = np.where(neg > 0, 100 - 100 / (1 + pos / neg.replace(0, np.nan)),
                                      np.where(pos > 0, 100.0, np.nan))

    rng = (df["high"] - df["low"]).replace(0, np.nan)
    df["_mfv"] = (((df["close"] - df["low"]) - (df["high"] - df["close"])) / rng) * even
    df["_even"] = even
    df["chaikin_money_flow"] = (_roll(df, "_mfv", 20, "sum")
                                / _roll(df, "_even", 20, "sum").replace(0, np.nan))

    df["_upvol"] = even.where(ret > 0, 0.0)
    df["_dnvol"] = even.where(ret < 0, 0.0)
    df["up_down_volume_ratio"] = (_roll(df, "_upvol", 50, "sum")
                                  / _roll(df, "_dnvol", 50, "sum").replace(0, np.nan))

    # ---- liquidity ----
    dollar = (df["close"] * even).replace(0, np.nan)
    df["_amihud1"] = ret.abs() / dollar
    df["amihud"] = _roll(df, "_amihud1", 21, "mean") * 1e9

    # ---- beta against the benchmark ----
    if bench is not None and not bench.empty:
        # The benchmark's return is computed on its own series BEFORE the merge: on the
        # merged frame (sorted by ticker, not grouped) each ticker's first row would
        # take SPY's "return" from the previous ticker's last date.
        b = bench[["date", "close"]].drop_duplicates("date").sort_values("date")
        b = b.assign(_bret=b["close"].pct_change())[["date", "_bret"]]
        df = df.merge(b, on="date", how="left")
        df = df.sort_values(["ticker", "date"])
        # Rolling cov/var in closed form: E[xy] - E[x]E[y] over a 252-day window.
        df["_rrb"] = df["_ret"] * df["_bret"]
        w = 252
        exy = _roll(df, "_rrb", w, "mean", minp=60)
        ex = _roll(df, "_ret", w, "mean", minp=60)
        ey = _roll(df, "_bret", w, "mean", minp=60)
        vy = _roll(df, "_bret", w, "var", minp=60)
        df["beta"] = ((exy - ex * ey) * w / (w - 1)) / vy.replace(0, np.nan)

    return df.drop(columns=[c for c in df.columns if c.startswith("_")])


# Every professional metric the panel can produce — the factor list the IC harness reads.
PROFESSIONAL_FACTORS = (
    "realized_vol", "vol_percentile", "downside_vol", "drawdown_from_high",
    "dist_52w_high", "dist_52w_low", "trend_slope", "trend_r2", "ma_slope",
    "plus_di", "minus_di", "di_spread", "bollinger_width", "squeeze_percentile",
    "money_flow_index", "chaikin_money_flow", "up_down_volume_ratio", "amihud",
    "beta",
)
