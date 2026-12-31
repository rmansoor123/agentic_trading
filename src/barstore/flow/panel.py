"""The flow panel: pressure metrics per (ticker, date) inside the tradeable universe.

Shares the lab's universe rules (price >= $5 and 20-day dollar volume >= $1M on RAW,
as-traded prices; the "large" universe adds point-in-time market cap >= $2B =
split_close x current shares) so results are comparable with the signal lab's.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab.engine import market_days

from barstore.flow import pressure as P

MIN_PRICE = 5.0
MIN_DOLLAR_VOLUME = 1e6
LARGE_CAP = 2e9


def load_short_volume(store, tickers, start: str | None = None) -> dict[str, pd.DataFrame]:
    sv = store.load(tickers=tickers, start=start)
    if sv.empty:
        return {}
    sv = sv[["date", "ticker", "short_volume", "finra_volume"]]
    return {t: g.drop(columns="ticker") for t, g in sv.groupby("ticker", sort=False)}


def load_short_interest(si: pd.DataFrame, tickers) -> dict[str, pd.DataFrame]:
    if si is None or si.empty:
        return {}
    si = si[si["ticker"].isin(set(tickers))]
    return {t: g for t, g in si.groupby("ticker", sort=False)}


def build(bars: pd.DataFrame, sv: dict, si: dict, shares: pd.Series, horizons=(),
          keep_from: str | None = None, metrics=P.METRICS) -> pd.DataFrame:
    """`bars`: adjusted OHLC + raw volume + raw_close + split_close (lab's
    load_adjusted_bars). Returns universe rows only, with `large` flagging the $2B+
    subset, the metrics as float32 and fwd_<h>d when horizons are given."""
    fwd = [f"fwd_{h}d" for h in horizons]
    keep = ["ticker", "date", "large", *metrics, *fwd]
    parts, days = [], market_days(bars["date"]) if len(bars) else None
    for t, g in bars.groupby("ticker", sort=False):
        g = g.sort_values("date").reset_index(drop=True)
        n = shares.get(t) if shares is not None else None
        m = P.ticker_metrics(g, sv.get(t), si.get(t), float(n) if n is not None else None,
                             horizons, days)
        raw = m["raw_close"].astype("float64")
        dv20 = (raw * m["volume"].astype("float64")).rolling(20, min_periods=20).mean()
        uni = (raw >= MIN_PRICE) & (dv20 >= MIN_DOLLAR_VOLUME)
        if keep_from is not None:
            uni &= m["date"] >= keep_from
        if not uni.any():
            continue
        cap = m["split_close"].astype("float64") * (float(n) if n else np.nan)
        m["large"] = (cap >= LARGE_CAP).to_numpy()
        m = m.loc[uni, keep]
        num = [c for c in keep if c not in ("ticker", "date", "large")]
        m[num] = m[num].astype("float32")
        parts.append(m)
    if not parts:
        return pd.DataFrame(columns=keep)
    return pd.concat(parts, ignore_index=True)
