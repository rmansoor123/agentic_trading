"""Flatten a Schwab option-chain response into one row per contract, and the per-underlying
daily summary the lab will test once enough history accrues (put/call volume, IV spread,
skew)."""
from __future__ import annotations

import numpy as np
import pandas as pd

CONTRACT_COLUMNS = ["date", "underlying", "underlying_price", "put_call", "expiry", "dte",
                    "strike", "bid", "ask", "last", "volume", "open_interest", "iv", "delta",
                    "gamma", "vega", "symbol"]


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return np.nan
    # Schwab marks missing greeks/IV with -999
    return np.nan if v <= -999 else v


def flatten_chain(resp: dict, date: str) -> pd.DataFrame:
    und = resp.get("symbol")
    px = _num((resp.get("underlying") or {}).get("last", resp.get("underlyingPrice")))
    rows = []
    for key, pc in (("callExpDateMap", "C"), ("putExpDateMap", "P")):
        for exp_key, strikes in (resp.get(key) or {}).items():
            expiry = exp_key.split(":")[0]
            for contracts in strikes.values():
                for c in contracts:
                    rows.append({"date": date, "underlying": und, "underlying_price": px,
                                 "put_call": pc, "expiry": expiry,
                                 "dte": _num(c.get("daysToExpiration")),
                                 "strike": _num(c.get("strikePrice")), "bid": _num(c.get("bid")),
                                 "ask": _num(c.get("ask")), "last": _num(c.get("last")),
                                 "volume": _num(c.get("totalVolume")),
                                 "open_interest": _num(c.get("openInterest")),
                                 "iv": _num(c.get("volatility")), "delta": _num(c.get("delta")),
                                 "gamma": _num(c.get("gamma")), "vega": _num(c.get("vega")),
                                 "symbol": c.get("symbol")})
    return pd.DataFrame(rows, columns=CONTRACT_COLUMNS)


ATM_STRIKES = 3
MIN_DTE = 7
MAX_QUOTE_ERROR = 5.0      # vol points the bid-ask spreads alone could explain
DIVIDEND_SLACK_DAYS = 4
OVERDUE_DAYS = 45          # an expected dividend this late is still expected, not cancelled


def iv_spread(e: pd.DataFrame, rate: float) -> float:
    """Call minus put implied volatility (vol points) at the money, for one expiry
    (Cremers-Weinbaum). Schwab reports one IV for both sides of a strike, so it is read from
    prices: the put-call parity gap C - P - (S - K e^-rT) divided by vega, pooled over the
    strikes nearest the money that have two-sided quotes on both sides. Missing when the
    quotes are too wide to tell (MAX_QUOTE_ERROR)."""
    px, t = e.underlying_price.iloc[0], e.dte.iloc[0] / 365.0
    q = e[(e.bid > 0) & (e.ask >= e.bid) & (e.vega > 0)]
    q = q.assign(mid=(q.bid + q.ask) / 2).drop_duplicates(["strike", "put_call"])
    c = q[q.put_call == "C"].set_index("strike")
    p = q[q.put_call == "P"].set_index("strike")
    k = c.index.intersection(p.index)
    if not np.isfinite(px) or not np.isfinite(rate) or not len(k):
        return np.nan
    k = k[np.argsort(np.abs(k.to_numpy() - px), kind="stable")[:ATM_STRIKES]]
    gap = c.mid[k] - p.mid[k] - (px - k.to_numpy() * np.exp(-rate * t))
    vega = c.vega[k].sum()
    if ((c.ask - c.bid)[k] + (p.ask - p.bid)[k]).sum() / 2 / vega > MAX_QUOTE_ERROR:
        return np.nan
    return float(gap.sum() / vega)


def dividend_expected(actions: pd.DataFrame, day: str, days: pd.Series) -> set[str]:
    """Tickers likely to go ex-dividend within `days` (per ticker) of `day`, from their own payment rhythm
    (known on `day`). A dividend moves put-call parity, so their IV spread is not read."""
    a = actions[(actions["type"] == "dividend") & (actions["ex_date"].astype(str) <= day)]
    a = a.assign(ex=pd.to_datetime(a["ex_date"])).drop_duplicates(["ticker", "ex"])
    a = a[a["ex"] >= pd.Timestamp(day) - pd.Timedelta(days=800)].sort_values(["ticker", "ex"])
    a["step"] = a.groupby("ticker")["ex"].diff().dt.days
    g = a.groupby("ticker").agg(last=("ex", "last"), step=("step", "median")).dropna()
    due = (g["last"] - pd.Timestamp(day)).dt.days + g["step"]
    limit = days.reindex(g.index) + DIVIDEND_SLACK_DAYS
    return set(g.index[(due >= -OVERDUE_DAYS) & (due <= limit)])


def nearest_expiry(contracts: pd.DataFrame) -> pd.Series:
    """Days to the expiry the summary reads, per underlying."""
    return contracts[contracts["dte"] >= MIN_DTE].groupby("underlying")["dte"].min()


def summarize(contracts: pd.DataFrame, rate: float = np.nan,
              no_spread: frozenset | set = frozenset()) -> pd.DataFrame:
    """Per (date, underlying): call/put volume and OI, put/call volume ratio, the nearest
    expiry's call-minus-put IV spread (see iv_spread; missing without a `rate` or for the
    `no_spread` tickers) and the 25-delta put minus at-the-money IV (Xing-Zhang-Zhao skew)."""
    out = []
    for (d, u), g in contracts.groupby(["date", "underlying"], sort=False):
        calls, puts = g[g.put_call == "C"], g[g.put_call == "P"]
        rec = {"date": d, "underlying": u, "call_volume": calls.volume.sum(),
               "put_volume": puts.volume.sum(), "call_oi": calls.open_interest.sum(),
               "put_oi": puts.open_interest.sum()}
        rec["pc_volume"] = rec["put_volume"] / rec["call_volume"] if rec["call_volume"] > 0 else np.nan
        near = g[g.dte >= MIN_DTE]
        rec["iv_spread"] = rec["skew"] = np.nan
        if len(near):
            e = near[near.dte == near.dte.min()]
            px = e.underlying_price.iloc[0]
            if np.isfinite(px):
                k = e.loc[(e.strike - px).abs().idxmin(), "strike"]
                atm_c = e[(e.strike == k) & (e.put_call == "C")].iv
                if u not in no_spread:
                    rec["iv_spread"] = iv_spread(e, rate)
                p = e[(e.put_call == "P") & e.delta.notna()]
                if len(p) and len(atm_c):
                    p25 = p.loc[(p.delta + 0.25).abs().idxmin(), "iv"]
                    rec["skew"] = float(p25 - atm_c.iloc[0])
        out.append(rec)
    return pd.DataFrame(out)
