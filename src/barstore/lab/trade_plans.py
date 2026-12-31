"""Entries with a stop, a target and a time limit, judged as whole trades.
Spec docs/superpowers/specs/2026-12-25-trade-plans-design.md; every number here was fixed before the first run."""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_PRICE, MIN_DOLLARS = 5.0, 20e6
PLANS = {"swing": {"stop": 2.0, "target": 3.0, "trail": False, "days": 10},
         "trend": {"stop": 3.0, "target": None, "trail": True, "days": 63},
         "time": {"stop": None, "target": None, "trail": False, "days": 10}}


def rsi(close: pd.DataFrame, n: int) -> pd.DataFrame:
    d = close.diff()
    up, dn = (x.ewm(alpha=1 / n, min_periods=n, adjust=False).mean() for x in (d.clip(lower=0), -d.clip(upper=0)))
    return 100 * up / (up + dn)


def atr(w: dict, n: int = 14) -> pd.DataFrame:
    prev = w["close"].shift(1)
    tr = np.fmax(w["high"] - w["low"], np.fmax((w["high"] - prev).abs(), (w["low"] - prev).abs()))
    return tr.rolling(n, min_periods=n).mean()


def eligible(w: dict) -> pd.DataFrame:
    dv = (w["raw_close"] * w["volume"]).rolling(20, min_periods=20).mean()
    return (w["raw_close"] >= MIN_PRICE) & (dv >= MIN_DOLLARS)


def signals(w: dict, ok: pd.DataFrame) -> dict[tuple[str, int], pd.DataFrame]:
    """{(setup, side): dates x tickers bool}, known at that day's close."""
    c = w["close"]
    m50, m200 = c.rolling(50, min_periods=50).mean(), c.rolling(200, min_periods=200).mean()
    money = w["raw_close"] * w["volume"]             # dollars, so a split does not look like volume
    busy = money >= 1.5 * money.rolling(20, min_periods=20).mean().shift(1)
    r2, wk = rsi(c, 2), c / c.shift(5) - 1
    rank = (c / c.shift(126) - 1).where(ok).rank(axis=1, pct=True)
    off_high, off_low = c / c.rolling(20, min_periods=20).max() - 1, c / c.rolling(20, min_periods=20).min() - 1
    s = {("pullback", 1): (c > m200) & (m50 > m200) & (r2 < 10), ("pullback", -1): (c < m200) & (m50 < m200) & (r2 > 90),
         ("breakout", 1): (c >= c.rolling(55, min_periods=55).max()) & busy & (c > m200), ("breakout", -1): (c <= c.rolling(55, min_periods=55).min()) & busy & (c < m200),
         ("leader dip", 1): (rank > 0.8) & (off_high >= -0.15) & (off_high <= -0.05) & (c > m50), ("leader dip", -1): (rank <= 0.2) & (off_low >= 0.05) & (off_low <= 0.15) & (c < m50),
         ("washout", 1): (wk <= -0.10) & (c > m200), ("washout", -1): (wk >= 0.10) & (c < m200)}
    return {k: v & ok for k, v in s.items()}


def simulate(w: dict, sig: pd.DataFrame, a: pd.DataFrame, side: int, stop, target, trail: bool, days: int) -> pd.DataFrame:
    """One row a trade: t (signal row), j (ticker column), k (sessions held), ret (as traded), how it ended. A bar that touches
    stop and target is a stop; an open past either fills there, before anything else that day."""
    from barstore.lab import engine as E
    z = E.simulate({**{k: w[k] for k in ("open", "high", "low", "close")}, "atr": a}, (sig & (a > 0)).to_numpy(), side, out=E.Exit(days=days - 1, stop=stop or None, target=target / stop if target else None, trail=stop if trail else None), cost=0)
    z = E.sample(z)
    return pd.DataFrame({"t": z["t"], "j": z["j"], "k": z["leave"] - z["t"], "ret": z["gross"], "risk": z["risk"], "how": z["how"]}).sort_values(["t", "j"]).reset_index(drop=True)


def average_paths(w: dict, ok: pd.DataFrame, days: int) -> np.ndarray:
    """[t, k]: the average eligible stock from the open after t to the close k sessions after t."""
    O, C = w["open"].to_numpy(), w["close"].ffill().to_numpy()
    n = len(O)
    out = np.full((n, days + 1), np.nan)
    base = np.where(ok.to_numpy()[:-1], O[1:], np.nan)
    for k in range(1, days + 1):
        x = C[k:] / base[:n - k] - 1 if k > 1 else C[1:] / base - 1
        with np.errstate(all="ignore"):
            cnt = np.isfinite(x).sum(axis=1)
            out[:n - k, k] = np.where(cnt > 0, np.nansum(np.clip(x, -0.9, 2.0), axis=1) / np.maximum(cnt, 1), np.nan)
    return out
