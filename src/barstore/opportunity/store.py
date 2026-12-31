"""data/opportunity/: features/YEAR.parquet and outcomes/YEAR.parquet, one row for each stock and day that could be traded, same rows in the same order, and meta.json. Built by scripts/build_opportunities.py."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.opportunity import outcomes as O

KEYS = ["ticker", "date"]


def shipped(name: str) -> dict:
    """A result that is kept with the code: movers.json, odds.json."""
    f = Path(__file__).with_name(name)
    return json.loads(f.read_text()) if f.exists() else {}


def years(root: str | Path) -> list[int]:
    return sorted(int(f.stem) for f in (Path(root) / "outcomes").glob("*.parquet"))


def read(root: str | Path, features: list[str] = (), outcomes: list[str] = (), first: int = 0, last: int = 9999) -> pd.DataFrame:
    """The rows of these years with the chosen columns of both tables."""
    out = []
    for y in years(root):
        if first <= y <= last:
            a = pd.read_parquet(Path(root) / f"features/{y}.parquet", columns=[*KEYS, "sector", "industry", *features])
            out.append(pd.concat([a, pd.read_parquet(Path(root) / f"outcomes/{y}.parquet", columns=list(outcomes))], axis=1) if len(outcomes) else a)
    return pd.concat(out, ignore_index=True)


def usable(state: pd.Series | np.ndarray) -> np.ndarray:
    return np.isin(np.asarray(state), O.USABLE)


def one(root: str | Path, ticker: str, day: str) -> dict | None:
    """Everything known about one stock on a day (or the last day before it on which it could be traded), and what happened."""
    y = int(day[:4])
    for k in (y, y - 1):
        f = Path(root) / f"features/{k}.parquet"
        if f.exists():
            a = pd.read_parquet(f, filters=[("ticker", "==", ticker), ("date", "<=", day)])
            if len(a):
                d = a["date"].max()
                b = pd.read_parquet(Path(root) / f"outcomes/{k}.parquet", filters=[("ticker", "==", ticker), ("date", "==", d)])
                return {"features": a[a["date"] == d].iloc[0].to_dict(), "outcomes": b.iloc[0].to_dict()}
    return None


def meta(root: str | Path) -> dict:
    f = Path(root) / "meta.json"
    return json.loads(f.read_text()) if f.exists() else {}
