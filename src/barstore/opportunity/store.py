"""data/opportunity/: features/YEAR.parquet and outcomes/YEAR.parquet, one row for each stock and day that could be traded, and meta.json. Built by scripts/build_opportunities.py.
The two tables are joined only on `sid` and `date`, never on the order of their rows; a row without its partner, or with two, is an error.
sid: the symbol a security traded under and its first day of trading, as `PARA.2025-08-07`. A symbol can pass to another company; a sid cannot."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.opportunity import outcomes as O

KEYS = ["sid", "date"]


class Mismatch(ValueError):
    """Features and outcomes do not describe the same stocks and days."""


def sid(ticker: str, first: str) -> str:
    return re.sub(r"(_old\d*)?~?$", "", ticker) + "." + str(first)[:10]


def join(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """The features a with the outcomes b of the same security and day."""
    for name, x in (("features", a), ("outcomes", b)):
        if x[KEYS].isna().any().any() or x.duplicated(KEYS).any():
            raise Mismatch(f"{name}: a security has two rows for one day, or none")
    m = a.merge(b, on=KEYS, how="left", indicator=True, validate="one_to_one")
    if len(a) != len(b) or not m["_merge"].eq("both").all():
        raise Mismatch(f"{int(m['_merge'].ne('both').sum())} of {len(a)} feature rows have no outcome, {len(b)} outcomes")
    return m.drop(columns="_merge")


def shipped(name: str) -> dict:
    """A result that is kept with the code: movers.json, odds.json."""
    f = Path(__file__).with_name(name)
    return json.loads(f.read_text()) if f.exists() else {}


def years(root: str | Path) -> list[int]:
    return sorted(int(f.stem) for f in (Path(root) / "outcomes").glob("*.parquet"))


def read(root: str | Path, features: list[str] = (), outcomes: list[str] = (), first: int = 0, last: int = 9999, raw: bool = False) -> pd.DataFrame:
    """The rows of these years with the chosen columns of both tables. A return whose price record cannot be trusted comes as unknown, also when the caller did not ask for its state; `raw` is for looking at the records themselves."""
    out = []
    need = sorted({int(m[2]) for c in outcomes if (m := re.fullmatch(r"([a-z]+)_(\d+)", c)) and m[1] in O.PER_HORIZON})
    more = [f"state_{h}" for h in need if f"state_{h}" not in outcomes] if not raw else []
    for y in years(root):
        if first <= y <= last:
            a = pd.read_parquet(Path(root) / f"features/{y}.parquet", columns=[*KEYS, "ticker", "sector", "industry", *features])
            out.append(join(a, pd.read_parquet(Path(root) / f"outcomes/{y}.parquet", columns=[*KEYS, *outcomes, *more])) if len(outcomes) else a)
            if need and not raw:
                O.believed(out[-1], need)
                out[-1] = out[-1].drop(columns=more)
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
                a = a[a["date"] == a["date"].max()]
                b = pd.read_parquet(Path(root) / f"outcomes/{k}.parquet", filters=[("sid", "==", a["sid"].iloc[0]), ("date", "==", a["date"].iloc[0])])
                join(a[KEYS], b[KEYS])
                return {"features": a.iloc[0].to_dict(), "outcomes": b.iloc[0].to_dict()}
    return None


def meta(root: str | Path) -> dict:
    f = Path(root) / "meta.json"
    return json.loads(f.read_text()) if f.exists() else {}
