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


def summarize(contracts: pd.DataFrame) -> pd.DataFrame:
    """Per (date, underlying): call/put volume and OI, put/call volume ratio, the call-minus-put
    IV spread of the nearest expiry's at-the-money pair (Cremers-Weinbaum), and the 25-delta
    put minus at-the-money call IV (Xing-Zhang-Zhao skew)."""
    out = []
    for (d, u), g in contracts.groupby(["date", "underlying"], sort=False):
        calls, puts = g[g.put_call == "C"], g[g.put_call == "P"]
        rec = {"date": d, "underlying": u, "call_volume": calls.volume.sum(),
               "put_volume": puts.volume.sum(), "call_oi": calls.open_interest.sum(),
               "put_oi": puts.open_interest.sum()}
        rec["pc_volume"] = rec["put_volume"] / rec["call_volume"] if rec["call_volume"] > 0 else np.nan
        near = g[g.dte >= 7]
        rec["iv_spread"] = rec["skew"] = np.nan
        if len(near):
            e = near[near.dte == near.dte.min()]
            px = e.underlying_price.iloc[0]
            if np.isfinite(px):
                k = e.loc[(e.strike - px).abs().idxmin(), "strike"]
                atm_c = e[(e.strike == k) & (e.put_call == "C")].iv
                atm_p = e[(e.strike == k) & (e.put_call == "P")].iv
                if len(atm_c) and len(atm_p):
                    rec["iv_spread"] = float(atm_c.iloc[0] - atm_p.iloc[0])
                p = e[(e.put_call == "P") & e.delta.notna()]
                if len(p) and len(atm_c):
                    p25 = p.loc[(p.delta + 0.25).abs().idxmin(), "iv"]
                    rec["skew"] = float(p25 - atm_c.iloc[0])
        out.append(rec)
    return pd.DataFrame(out)
