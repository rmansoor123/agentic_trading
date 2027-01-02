"""Adjusted prices for thousands of stocks in seconds: the same numbers as `panel.load_adjusted_bars`
(tests/test_fast_bars.py), read once instead of once a stock, as dates x tickers tables."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from barstore.lab import volume as V

FIELDS = ("open", "high", "low", "close")
BIG = 0.25


def factors(dates: np.ndarray, closes: np.ndarray, actions: list[tuple[str, str, float]], check: bool = False) -> np.ndarray:
    """Back-adjustment for each bar. `dates` ascending; `closes` as traded; actions (ex_date, type, value). `check`: a dividend
    over a quarter of the price counts only if the price fell by half of it that day (some records are in another currency or another company's)."""
    f = np.ones(len(dates))
    for ex, kind, value in actions:
        i = np.searchsorted(dates, ex)               # bars before the ex-date
        if i == 0:
            continue
        if kind == "split":
            f[:i] *= 1.0 / value
        elif kind == "dividend" and closes[i - 1] > 0:
            if check and value > BIG * closes[i - 1] and (value >= closes[i - 1] or i == len(dates) or closes[i] > closes[i - 1] - value / 2):
                continue
            f[:i] *= (closes[i - 1] - value) / closes[i - 1]
    return f


def tables(data_dir: str, tickers, start: str, end: str, sessions: list[str], true_dividends: bool = False) -> dict[str, pd.DataFrame]:
    """open/high/low/close adjusted as of `end`, plus raw_close and volume as traded, and volume_even in the shares of `end`, for comparing days; ahead: what one share of the day has become by now, for share counts the vendor restates. `true_dividends`: dividends in the shares of their
    day (splits.dividends_as_traded); off by default so finished studies can be repeated."""
    want = sorted(set(tickers))
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", *FIELDS, "volume"],
                        filters=[("date", ">=", start), ("date", "<=", end), ("ticker", "in", want)])
    b["date"] = b["date"].astype(str)
    b = b.sort_values(["ticker", "date"], kind="stable").reset_index(drop=True)
    a = pd.read_parquet(os.path.join(data_dir, "corporate_actions.parquet"))
    a = a[a["ticker"].isin(set(want))].sort_values("ex_date", kind="stable")
    if true_dividends:
        from barstore.splits import dividends_as_traded
        a = dividends_as_traded(a).sort_values("ex_date", kind="stable")            # with every split known today, also those after `end`: the vendor has already restated old dividends for them
    cut = a[a["type"].eq("split")]
    every: dict = {}
    for t, d, v in zip(cut["ticker"], cut["ex_date"].astype(str), cut["value"]):
        every.setdefault(t, []).append((d, float(v)))
    a = a[a["ex_date"].astype(str) <= end]
    acts: dict = {}
    for t, d, k, v in zip(a["ticker"], a["ex_date"].astype(str), a["type"], a["value"]):
        acts.setdefault(t, []).append((d, k, float(v)))
    vol = b["volume"].to_numpy("float64").copy()
    even, ahead = vol.copy(), np.ones(len(b))
    dates, closes, f = b["date"].to_numpy(dtype=object), b["close"].to_numpy("float64"), np.ones(len(b))
    names, first = np.unique(b["ticker"].to_numpy(dtype=object), return_index=True)
    for t, i, j in zip(names, first, [*first[1:], len(b)]):
        if t in acts:
            f[i:j] = factors(dates[i:j], closes[i:j], acts[t], check=true_dividends)
    for t, i, j in zip(names, first, [*first[1:], len(b)]):
        if t in every:
            vol[i:j] = V.as_traded(dates[i:j], vol[i:j], every[t])
            ahead[i:j] = V.shares(dates[i:j], every[t], "9999")
            even[i:j] = vol[i:j] * V.shares(dates[i:j], every[t], end)
    days = pd.Index(sorted(sessions))
    r, c = days.get_indexer(b["date"]), np.searchsorted(names, b["ticker"].to_numpy(dtype=object))
    keep = r >= 0

    def wide(v):
        out = np.full((len(days), len(names)), np.nan)
        out[r[keep], c[keep]] = v[keep]
        return pd.DataFrame(out, index=days, columns=names)
    return {**{k: wide(b[k].to_numpy("float64") * f) for k in FIELDS}, "raw_close": wide(closes), "volume": wide(vol), "volume_even": wide(even), "ahead": wide(ahead)}
