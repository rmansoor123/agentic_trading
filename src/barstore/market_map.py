"""Market map — what drove SPY on a given day.

Pure math, no I/O. A cap-weighted index's daily return is the sum over its
holdings of (yesterday's weight x today's return), so attributing it is exact
once the weights are known. The vendor gives the weights on one date (a holdings
snapshot); on any other date they are recovered by drifting with relative price:

    w_t,i  ∝  w_anchor,i x close_t,i / close_anchor,i

which is what a buy-and-hold portfolio does between rebalances. That is a good
approximation for months, and a poor one across index reconstitutions, so the
caller bounds the window and keeps a snapshot history to anchor nearer each date.

Inputs are wide frames of adjusted closes: index = date (str), columns = ticker.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Attribution:
    by_stock: pd.DataFrame     # date x ticker, contribution to the index return (fraction)
    by_sector: pd.DataFrame    # date x sector, the same summed by sector
    index_ret: pd.Series       # date -> estimated index return (sum of contributions)
    weights: pd.DataFrame      # date x ticker, the weight each return was applied to (prior close)
    returns: pd.DataFrame      # date x ticker, the holding's return that day


def resolve_holdings(holdings: pd.DataFrame, aliases: dict[str, str],
                     available: set[str]) -> tuple[pd.DataFrame, float]:
    """Map vendor holding codes onto stored tickers.

    `holdings` has ticker, sector, weight (fraction of the index). Vendor codes
    can lag a ticker change (MMC -> MRSH); `aliases` fixes those. Holdings we have
    no prices for are dropped. Returns (resolved holdings, covered weight) where
    covered weight is the share of the index that could be priced.
    """
    h = holdings.copy()
    h["ticker"] = h["ticker"].map(lambda t: aliases.get(t, t))
    h = h[h["ticker"].isin(available)]
    agg = {"weight": "sum"}
    agg.update({c: "first" for c in h.columns if c not in ("ticker", "weight")})
    out = h.groupby("ticker", sort=False, as_index=False).agg(agg)
    return out.reset_index(drop=True), float(out["weight"].sum())


def drifted_weights(base: pd.Series, closes: pd.DataFrame, anchor: str) -> pd.DataFrame:
    """Index weights on every date, given `base` weights on the `anchor` date.

    A holding with no price on a date (not yet listed, halted) weighs zero that
    day; the rest are renormalised to sum to 1.
    """
    cols = [t for t in base.index if t in closes.columns]
    px = closes[cols]
    # last price on or before the anchor; if the window starts after it, the first
    before = px[px.index <= anchor]
    anchor_px = before.ffill().iloc[-1] if len(before) else px.bfill().iloc[0]
    rel = px.div(anchor_px).mul(base[cols])
    rel = rel.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    tot = rel.sum(axis=1).replace(0.0, np.nan)
    return rel.div(tot, axis=0).fillna(0.0)


def clean_closes(opens: pd.DataFrame, closes: pd.DataFrame, volume: pd.DataFrame, splits: pd.DataFrame, max_gap: int = 5) -> pd.DataFrame:
    """Adjusted closes fit for returns. Days without a trade are placeholders and are dropped. A split our stored prices
    already include shows as a false jump of the split's own size that does not reverse (LILA, June 2026): it is undone. A holding
    that did not trade for up to `max_gap` sessions keeps its last price."""
    out = closes.where(volume > 0)
    for t, ex, v in zip(splits["ticker"], splits["ex_date"].astype(str), splits["value"].astype(float)):
        if t not in out.columns or v <= 0 or abs(np.log(v)) < np.log(1.25):
            continue
        j = int(out.index.searchsorted(ex))
        if not 0 < j < len(out):
            continue
        size, c = np.log(v), closes[t].to_numpy(float)
        night = np.log(opens[t].iloc[j] / c[j - 1])                            # a quarter: MOVE really opened 12% lower on its 1.358 split
        around = np.log(c[min(j + 2, len(c) - 1)] / c[max(j - 3, 0)])        # a break recorded a day off cancels out here
        if abs(night - size) < abs(size) / 4 and abs(around - size) < abs(size) / 2:
            out.iloc[:j, out.columns.get_loc(t)] *= v
    return out.ffill(limit=max_gap)


def drop_bad_prints(closes: pd.DataFrame, jump: float = 1.5) -> pd.DataFrame:
    """For funds only: a close that jumps by half or more and is back the next day is a wrong price (ETHA, 5 October 2026: a split
    applied a day early). It takes the close before it."""
    step = np.log(closes).diff()
    back = step.shift(-1)
    bad = (step.abs() > np.log(jump)) & ((step + back).abs() < step.abs() * 0.1)
    return closes.where(~bad, closes.shift(1))


COMPARE = ("6M", "YTD", "1Y", "3Y", "5Y", "10Y")


def compare(closes: pd.DataFrame) -> pd.DataFrame:
    """Each fund's return to the last close over the COMPARE periods, one row a fund. 6 months and 1 year are 126 and 252 sessions, as on
    the page's buttons; the longer ones start at the last close on or before the same date years ago. Empty when it did not trade then."""
    d, last = closes.index, closes.index[-1]
    years = {f"{n}Y": int(d.searchsorted((pd.Timestamp(last) - pd.DateOffset(years=n)).strftime("%Y-%m-%d"), side="right")) - 1 for n in (3, 5, 10)}
    at = {"6M": len(d) - 127, "YTD": int(d.searchsorted(last[:4] + "-01-01")) - 1, "1Y": len(d) - 253, **years}
    out = pd.DataFrame({k: closes.iloc[-1] / closes.iloc[at[k]] - 1 if at[k] >= 0 else np.nan for k in COMPARE}, index=closes.columns)
    return out.rename_axis("ticker").reset_index()


def daily_returns(closes: pd.DataFrame) -> pd.DataFrame:
    """Close-to-close returns; the first date (no prior close) is dropped."""
    return closes.pct_change(fill_method=None).iloc[1:]


def attribute(closes: pd.DataFrame, base: pd.Series, sectors: pd.Series,
              anchor: str) -> Attribution:
    """Contribution of each holding and sector to the index return, every day."""
    w = drifted_weights(base, closes, anchor)
    r = daily_returns(closes[w.columns]).fillna(0.0)
    w_prev = w.shift(1).iloc[1:]
    by_stock = w_prev.mul(r)
    by_sector = by_stock.T.groupby(sectors.reindex(by_stock.columns).fillna("Other")).sum().T
    return Attribution(by_stock=by_stock, by_sector=by_sector,
                       index_ret=by_stock.sum(axis=1), weights=w_prev, returns=r)


def attribute_with_snapshots(
        closes: pd.DataFrame,
        snapshots: dict[str, tuple[pd.Series, pd.Series]]) -> Attribution:
    """`attribute` using, for each date, the latest snapshot on or before it.

    `snapshots` maps snapshot date -> (weights, sectors). Dates older than every
    snapshot use the earliest one.
    """
    if not snapshots:
        raise ValueError("no holdings snapshots")
    order = sorted(snapshots)
    dates = closes.index[1:]
    pick = pd.Series(order[0], index=dates)
    for s in order[1:]:
        pick[dates >= s] = s

    parts = []
    for s in order:
        days = pick.index[pick == s]
        if len(days) == 0:
            continue
        weights, sectors = snapshots[s]
        parts.append((attribute(closes, weights, sectors, anchor=s), days))

    def stitch(field: str) -> pd.DataFrame:
        return pd.concat([getattr(a, field).loc[d] for a, d in parts]).fillna(0.0).sort_index()

    by_stock = stitch("by_stock")
    return Attribution(by_stock=by_stock, by_sector=stitch("by_sector"),
                       index_ret=by_stock.sum(axis=1), weights=stitch("weights"),
                       returns=stitch("returns"))
