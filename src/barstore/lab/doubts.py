"""Days on which a price record cannot be trusted, so that no outcome is measured across them unnoticed.

kind          doubt  what it is
split         yes    a recorded split that fits the price in no way, or not clearly: real crash and split may fall together
unexplained   yes    a calm stock falls 38% or rises 60% on ordinary trading while the market does not, or the trading had all but stopped: a missing split, spin-off or payment, or stray prints
gap           yes    no price, and nothing says whether trading was halted or the row is missing
halt          no     no price, and FINRA, which knew the stock that week, reports no trade either: a real halt, sold at the next open
hole          no     no price, but FINRA reports trades: the row is missing, the stock could be traded
`doubt` rows take the outcomes that depend on them out of every average. The others are kept and counted."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab.listings import HALTED

FELL, ROSE, CALM, ORDINARY, STOPPED = 0.62, 1.60, 0.035, 1.5, 0.1      # as in testset.false_crashes, and the same for rises
KINDS = {"split": True, "unexplained": True, "gap": True, "halt": False, "hole": False}
FINRA_FROM = "2018-08-01"


def jumps(c: np.ndarray, raw: np.ndarray, volume: np.ndarray, least: float = 2e7) -> np.ndarray:
    """dates x stocks: a day's move that nothing explains. c: adjusted closes, NaN where not traded."""
    with np.errstate(all="ignore"):
        last = pd.DataFrame(c).ffill(limit=3).shift(1).to_numpy()
        m, dollars = c / last, raw * volume
        usual = pd.DataFrame(dollars).rolling(20, min_periods=10).median().shift(1).to_numpy()
        swing = pd.DataFrame(np.log(m)).rolling(20, min_periods=15).std().shift(1).to_numpy()
        market = np.nanmedian(m, axis=1)[:, None]
        x = dollars / usual
        big = ((m < FELL) & (market > 0.97)) | ((m > ROSE) & (market < 1.03))
        return big & (usual > least) & (((x < ORDINARY) & (swing < CALM)) | (x < STOPPED))


def finra(folder: str | Path, days: set[str], names: set[str]) -> pd.DataFrame:
    """date, name, volume: the trades FINRA reports for these names on these days."""
    out = []
    for d in sorted(days):
        f = Path(folder) / f"{d}.parquet"
        if f.exists():
            x = pd.read_parquet(f, columns=["ticker", "finra_volume"])
            x["name"] = x["ticker"].str.replace("/", "-", regex=False).str.replace(".", "-", regex=False)
            out.append(x[x["name"].isin(names) & (x["finra_volume"] > 0)].assign(date=d)[["date", "name", "finra_volume"]])
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["date", "name", "finra_volume"])


def gaps(traded: np.ndarray, usable: np.ndarray, days: list[str], tickers: list[str], folder: str | Path | None) -> pd.DataFrame:
    """One row for each session a stock did not trade between two that it did, when it was usable before. traded, usable: dates x stocks."""
    T, rows = len(days), []
    for j in np.flatnonzero((~traded).any(0)):
        on = np.flatnonzero(traded[:, j])
        for a, b in zip(on[:-1], on[1:]):
            if b - a > 1 and usable[a, j]:
                rows += [(tickers[j], days[k], a, b) for k in range(a + 1, b)]
    g = pd.DataFrame(rows, columns=["ticker", "date", "a", "b"])
    if g.empty:
        return g.assign(kind="")[["ticker", "date", "kind"]]
    g["name"] = g["ticker"].str.replace("~", "", regex=False).str.replace(r"_old\d*$", "", regex=True)
    g["kind"] = np.where(g["ticker"].isin(HALTED), "halt", "gap")
    late = g[g["date"] >= FINRA_FROM]
    if folder is not None and len(late):
        near = {days[k] for a, b in set(zip(late["a"], late["b"])) for k in (a - 1, a, b, min(b + 1, T - 1))}
        x = finra(folder, set(late["date"]) | near, set(late["name"]))
        seen, have = set(zip(x["date"], x["name"])), {d for d in set(late["date"]) | near if (Path(folder) / f"{d}.parquet").exists()}
        for i, r in late.iterrows():
            if r["date"] not in have:
                continue
            if (r["date"], r["name"]) in seen:
                g.at[i, "kind"] = "hole"
            elif g.at[i, "kind"] == "gap" and all((days[k], r["name"]) in seen for k in (r["a"], r["b"])):      # FINRA had it the session before and the session after
                g.at[i, "kind"] = "halt"
    return g[["ticker", "date", "kind"]]


def find(D, data_dir: str | Path) -> pd.DataFrame:
    """Every doubtful day of the stocks in D (system.detectors.Data): ticker, date, kind, doubt."""
    root, days = Path(data_dir), list(D.I)
    traded = D.o.notna().to_numpy()
    j = jumps(D.c.where(D.o.notna()).to_numpy(float), D.raw.to_numpy(float), D.sold.to_numpy(float))
    t, k = np.nonzero(j)
    out = [pd.DataFrame({"ticker": [D.cols[x] for x in k], "date": [days[x] for x in t], "kind": "unexplained"})]
    usable = (D.raw.ffill(limit=3) > 5).to_numpy() & (D.dv > 2e7).to_numpy()
    out.append(gaps(traded, usable, days, list(D.cols), root / "flow/short_volume"))
    f = root / "repaired_splits.csv"
    if f.exists():
        s = pd.read_csv(f)
        s = s[s["did"].eq("left") & s["ticker"].isin(D.pos)]
        out.append(pd.DataFrame({"ticker": s["ticker"], "date": s["ex_date"].astype(str).str[:10], "kind": "split"}))
    z = pd.concat(out, ignore_index=True).drop_duplicates()
    return z.assign(doubt=z["kind"].map(KINDS)).sort_values(["ticker", "date"], ignore_index=True)
