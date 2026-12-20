"""Book inputs the lab panel does not carry: the FINRA flow metric and industry momentum.
Shared by the replay (scripts/run_book_replay.py) and the live book
(scripts/precompute_book.py) so both read exactly the same numbers."""
from __future__ import annotations

import os

import pandas as pd

from barstore.book.composite import Candidate
from barstore.flow import finra
from barstore.flow import pressure as FP

FLOW = Candidate("short_of_consolidated_5", "short_of_consolidated_5", -1, "flow")
IND = Candidate("industry_momentum_6_1", "ind_mom_6_1", 1, "industry")


def flow_column(bars: pd.DataFrame, data_dir: str) -> pd.DataFrame:
    """short_of_consolidated_5 per (ticker, date), point-in-time (FINRA day D is seen
    from D+1, barstore.flow.pressure)."""
    sv = finra.ShortVolumeStore(data_dir).load(tickers=sorted(bars["ticker"].unique()))
    if sv.empty:
        return pd.DataFrame(columns=["ticker", "date", FLOW.column])
    by = {t: g for t, g in sv.groupby("ticker", sort=False)}
    parts = []
    for t, g in bars.groupby("ticker", sort=False):
        s = by.get(t)
        if s is None:
            continue
        g = g.sort_values("date")[["date", "volume"]].reset_index(drop=True)
        m = FP.short_volume_metrics(g, s[["date", "short_volume", "finra_volume"]])
        parts.append(pd.DataFrame({"ticker": t, "date": m["date"],
                                   FLOW.column: m[FLOW.column].astype("float32")}))
    if not parts:
        return pd.DataFrame(columns=["ticker", "date", FLOW.column])
    return pd.concat(parts, ignore_index=True)


def industry_momentum(data_dir: str) -> pd.DataFrame | None:
    """group (industry), date, ind_mom_6_1: the equal-weight industry index's return from
    126 to 21 sessions ago (industries with >= 5 members)."""
    path = os.path.join(data_dir, "macro", "industries.parquet")
    if not os.path.exists(path):
        return None
    ind = pd.read_parquet(path, columns=["level", "group", "date", "index_ew", "n"])
    ind = ind[ind["level"] == "industry"].sort_values(["group", "date"])
    lvl = ind["index_ew"].where(ind["n"] >= 5)
    g = lvl.groupby(ind["group"])
    ind = ind.assign(ind_mom_6_1=(g.shift(21) / g.shift(126) - 1.0).astype("float32"))
    return ind[["group", "date", "ind_mom_6_1"]].dropna()


def attach(panel: pd.DataFrame, bars: pd.DataFrame, secs: pd.DataFrame,
           data_dir: str) -> pd.DataFrame:
    """Add sector, industry, the flow metric, market cap (split close x current shares)
    and industry momentum to a lab panel."""
    from barstore.lab.universes import share_counts
    shares = share_counts(secs)
    cap = bars[["ticker", "date"]].assign(
        cap=bars["split_close"].astype("float64") * bars["ticker"].map(shares).astype("float64"))
    panel = panel.merge(cap, on=["ticker", "date"], how="left")
    panel = panel.merge(flow_column(bars, data_dir), on=["ticker", "date"], how="left")
    meta = secs.drop_duplicates("ticker").set_index("ticker")
    sector = meta["sector"].replace({"Financials": "Financial Services"})
    panel["sector"] = panel["ticker"].map(sector).fillna("Unknown").replace("", "Unknown")
    panel["industry"] = panel["ticker"].map(meta["industry"])
    ind = industry_momentum(data_dir)
    if ind is not None:
        panel = panel.merge(ind.rename(columns={"group": "industry"}),
                            on=["industry", "date"], how="left")
    else:
        panel[IND.column] = pd.Series(float("nan"), index=panel.index, dtype="float32")
    return panel
