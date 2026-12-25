"""Insiders buying after a drop. Spec: docs/superpowers/specs/2026-12-25-drops-that-bounce-design.md"""
from __future__ import annotations

import numpy as np
import pandas as pd

WITHIN, MIN_VALUE = 10, 25_000.0


def insider_signal_days(drops: pd.DataFrame, insider: pd.DataFrame, days: list[str], need: int = 1) -> pd.DataFrame:
    """For each drop (`i` = its row in `days`, `ticker`): `signal`, the row of the session on which the
    `need`-th different officer or director had FILED a purchase of MIN_VALUE+ made after the drop
    day, within WITHIN sessions. A filing on a closed day counts for the next session."""
    d = np.asarray(days)
    p = insider[(insider["code"] == "P") & insider["relationship"].isin(["Officer", "Director"])
                & (insider["shares"] * insider["price"] >= MIN_VALUE)].copy()
    p = p.dropna(subset=["filing_date", "txn_date", "owner_cik"])
    p["f"] = np.searchsorted(d, p["filing_date"].astype(str).to_numpy())
    p["x"] = np.searchsorted(d, p["txn_date"].astype(str).to_numpy())
    by = {t: g.sort_values("f") for t, g in p[p["f"] < len(d)].groupby("ticker")}
    rows = []
    for i, t in zip(drops["i"], drops["ticker"]):
        g = by.get(t)
        if g is None:
            continue
        g = g[(g["x"] >= i) & (g["f"] > i) & (g["f"] <= i + WITHIN)].drop_duplicates("owner_cik")
        if len(g) >= need:
            rows.append((i, t, int(g["f"].iloc[need - 1])))
    return pd.DataFrame(rows, columns=["i", "ticker", "signal"])
