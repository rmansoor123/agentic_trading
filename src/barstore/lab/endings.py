"""Why does a price record stop? A company that left the exchange, a halt, a new symbol, or a feed that lost the stock are different things, and only the first one ends a trade at the last price.

FINRA reports the off-exchange trades of every US stock each day (flow/short_volume/DATE.parquet, from August 2018), so it can be asked whether a stock still traded after our record stops.
  delisted     the vendor lists it as gone, and FINRA had it until the end and not after                      proven
  listed gone  the vendor lists it as gone; before August 2018, or FINRA never had it: nothing to check with   believed, counted apart
  feed lost    FINRA still reports trades after our last price                                                 unresolved
  silent       trading stopped, but the vendor does not list it as gone: a long halt, a suspension, a new symbol, or a delisting not filed yet     unresolved
An unresolved ending gives no outcome. Nothing is guessed."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab.doubts import finra

PROVEN, BELIEVED, FEED, SILENT = "delisted", "listed gone", "feed lost", "silent"
RESOLVED = (PROVEN, BELIEVED)
LOOK, STILL = 10, 3                                    # sessions looked at after the last price; FINRA trades on this many of them mean that the stock went on
COLUMNS = ["ticker", "last", "kind", "after", "before"]


def symbol(t: pd.Series) -> pd.Series:
    """The symbol a stock traded under, without the marks of the test data."""
    return t.str.replace("~", "", regex=False).str.replace(r"_old\d*$", "", regex=True)


def find(last: pd.Series, sessions: list[str], folder: str | Path | None, alias: dict[str, str] | None = None) -> pd.DataFrame:
    """One row for each record that stops before the last session. last: ticker -> day of its last price; a ticker that ends in ~ is listed as gone by the vendor. alias: ticker -> the symbol it had at the end, where that is another.
    after, before: of the LOOK sessions after and before the end that FINRA has files for, those on which it reports trades (NaN: no files)."""
    x = last[last < sessions[-1]].rename_axis("ticker").rename("last").reset_index()
    if x.empty:
        return pd.DataFrame(columns=COLUMNS)
    x["name"], x["i"] = symbol(x["ticker"].replace(alias or {})), np.searchsorted(np.array(sessions), x["last"])
    files = {f.stem for f in Path(folder).glob("*.parquet")} if folder is not None and Path(folder).exists() else set()
    pairs = [(n, sessions[k], t, side) for t, n, i in zip(x["ticker"], x["name"], x["i"]) for side, ks in (("after", range(i + 1, min(i + 1 + LOOK, len(sessions)))), ("before", range(max(i - LOOK + 1, 0), i + 1)))
             for k in ks if sessions[k] in files]
    p = pd.DataFrame(pairs, columns=["name", "date", "ticker", "side"])
    if len(p):
        seen = finra(folder, set(p["date"]), set(p["name"])) if len(p) else pd.DataFrame(columns=["date", "name"])
        have = set(zip(seen["date"], seen["name"]))
        p["hit"] = [(d, n) in have for d, n in zip(p["date"], p["name"])]
        n = p.groupby(["ticker", "side"])["hit"].sum().unstack().reindex(columns=["after", "before"])
    else:
        n = pd.DataFrame(columns=["after", "before"], dtype=float)
    x = x.join(n, on="ticker")
    gone, after, before = x["ticker"].str.endswith("~"), x["after"], x["before"]
    x["kind"] = np.select([after >= STILL, gone & after.notna() & (before >= STILL), gone], [FEED, PROVEN, BELIEVED], SILENT)
    return x[COLUMNS]


def lost(root: str | Path, names) -> np.ndarray:
    """For each name: True where its record stops and nothing proves the company left. Read from endings.parquet of a test folder; without the file, every record that stops without the vendor's mark."""
    f = Path(root) / "endings.parquet"
    names = pd.Index(names)
    if f.exists():
        e = pd.read_parquet(f)
        return names.isin(e.loc[~e["kind"].isin(RESOLVED), "ticker"])
    return ~names.str.endswith("~")
