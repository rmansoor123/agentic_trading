"""Market value and price ratios of each company at the latest close.

They were downloaded once, mostly in August and September 2026, and never again, so by December four in ten companies were more than
15% out. Now the weekly company download (scripts/fetch_fundamentals.py) keeps the vendor's figures with their date, and each night
they are moved by the price change since then."""
from __future__ import annotations

import numpy as np
import pandas as pd

SAME = 0.02                 # vendor value and shares x price agree within this: a single share class
LOOK = 4                    # sessions up to the download the vendor's figure may belong to


def since_splits(splits: pd.DataFrame, fetched: pd.Series, as_of: str) -> pd.Series:
    """By ticker: new shares per old share from splits after the download."""
    s = splits[(splits["type"] == "split") & (splits["value"] > 0) & (splits["ex_date"].astype(str) <= as_of) & splits["ticker"].isin(fetched.index)]
    s = s[s["ex_date"].astype(str).to_numpy() > s["ticker"].map(fetched).to_numpy(dtype=str)] if len(s) else s
    return s.groupby("ticker")["value"].prod().reindex(fetched.index).fillna(1.0).astype(float)


def reprice(secs: pd.DataFrame, facts: pd.DataFrame, closes: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    """`secs` (the securities table) with the companies in `facts` valued at the last row of `closes` (as traded, date x ticker).
    A company without a price at both ends, or with no vendor figures yet, keeps what it has."""
    closes, as_of = closes.sort_index(), str(closes.index.max())
    f = facts.drop_duplicates("ticker").set_index("ticker")
    if "v_cap" not in f:
        return secs
    f = f[f["v_cap"].gt(0) & f.index.isin(closes.columns)]
    more, now = since_splits(splits, f["fetched"].astype(str), as_of), closes.ffill(limit=5).iloc[-1]
    new = {}
    for t, r in f.iterrows():
        before = closes[t][closes.index.astype(str) <= str(r["fetched"])].dropna().tail(LOOK)
        price = float(now[t]) if now[t] > 0 else np.nan
        if before.empty or not price > 0:
            continue
        shares = float(r["shares"]) if r["shares"] and r["shares"] > 0 else np.nan
        off = (r["v_cap"] / (shares * before) - 1).abs()
        base = float(before[off.idxmin()]) if off.notna().any() and off.min() <= SAME else float(before.iloc[-1])
        m = price * more[t] / base                   # what the holder of one share then has now
        cap = float(r["v_cap"]) * m
        ev = r["ev"] if r["ev"] and r["ev"] > 0 else np.nan
        row = {"market_cap": cap, "pe": r["v_pe"] * m, "peg": r["v_peg"] * m, "pb": r["v_pb"] * m, "ps": r["v_ps"] * m,
               "ev_ebitda": r["ev_ebitda"] * (max(ev + cap - r["v_cap"], 0) / ev if ev == ev else m), "dividend_yield": r["v_yield"] / m,
               "profit_margin": r["profit_margin"], "roe": r["roe"], "eps": r["eps"] / more[t], "eps_est_next_year": r["eps_next_year"] / more[t],
               "analyst_target": r["target"] / more[t]}
        if shares == shares:
            row["shares_outstanding"] = shares * more[t]
        new[t] = row
    if not new:
        return secs
    x = pd.DataFrame.from_dict(new, orient="index").astype(float).fillna(0.0)      # 0: unknown, as in the securities table
    x["shares_outstanding"] = x["shares_outstanding"].replace(0.0, np.nan) if "shares_outstanding" in x else np.nan
    out = secs.copy()
    hit = out["ticker"].isin(x.index)
    for c in x.columns:
        fresh = out.loc[hit, "ticker"].map(x[c])
        out.loc[hit, c] = fresh.fillna(out.loc[hit, c]).astype(float)
    return out
