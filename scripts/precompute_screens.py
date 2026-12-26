# scripts/precompute_screens.py
"""Write data/screens.json for the Screener page and add today's picks to data/screens_log.parquet, so each screen can be
scored later on what it really picked. No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_screens.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import averages as A, screens as S, splits, technicals as T   # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402

SHOW = 50


def build(data_dir: str) -> tuple[str, pd.DataFrame, dict[str, pd.DataFrame], dict]:
    def read(name, **k):
        return pd.read_parquet(os.path.join(data_dir, name), **k)
    names = S.universe(data_dir)
    start = S._back(data_dir, 420)
    days = sorted(read("bars.parquet", columns=["date"], filters=[("ticker", "==", "SPY"), ("date", ">=", start)])["date"].astype(str).unique())
    w = fast_bars.tables(data_dir, [*names, "SPY"], days[0], days[-1], days)
    spy = w["close"]["SPY"]
    bad = set(S.suspicious(w)) | mismatched(read, names, days)
    keep = [t for t in names if t in w["close"] and t not in bad]
    w = {k: v[keep] for k, v in w.items()}
    a = read("corporate_actions.parquet", filters=[("ticker", "in", keep)])
    x = S.table(w, spy, read("securities.parquet", columns=["ticker", "name", "sector", "industry", "market_cap"]).drop_duplicates("ticker").set_index("ticker"), read("fundamentals/facts.parquet").set_index("ticker"),
                read("fundamentals/quarters.parquet"), read("earnings.parquet"), split_adjusted(a))
    (far, crossed), (reads, signalled) = A.latest(w), T.latest(w)
    x = x.join(far).join(reads)
    hits = S.run(x)
    for tag, by, today in (("ma", "gap", crossed), ("ti", "t_score", signalled)):
        for (k, side), on in today.items():          # strongest first for buys, weakest first for shorts, then the most traded
            hits[f"{tag}_{k}_{'buy' if side > 0 else 'short'}"] = x[on.reindex(x.index).fillna(False).astype(bool)].sort_values([by, "money"], ascending=[side < 0, False])
    return days[-1], x, hits, {"stocks": len(names), "with_facts": int(x["fetched"].notna().sum()), "left_out": sorted(bad)}


def mismatched(read, names: list[str], days: list[str]) -> set[str]:
    """Stocks whose recorded split in the past year does not fall on the day the prices moved: their returns would be wrong."""
    a = read("corporate_actions.parquet", filters=[("ticker", "in", names), ("type", "==", "split")])
    a = a[(a["ex_date"].astype(str) > days[-253:][0]) & (a["ex_date"].astype(str) <= days[-1])]
    if a.empty:
        return set()
    b = read("bars.parquet", columns=["ticker", "date", "open", "close"], filters=[("ticker", "in", sorted(set(a["ticker"]))), ("date", ">=", days[0])])
    g = {t: x.sort_values("date").drop_duplicates("date").reset_index(drop=True) for t, x in b.groupby("ticker")}
    out = set()
    for t, ex, v in zip(a["ticker"], a["ex_date"].astype(str), a["value"].astype(float)):
        if t in g and v > 0 and max(v, 1 / v) >= splits.SURE:
            at = splits.break_at(g[t], ex, v)
            if at is None or at != int(g[t]["date"].astype(str).searchsorted(ex)):
                out.add(t)
    return out


def split_adjusted(a: pd.DataFrame) -> pd.DataFrame:
    """Dividends in today's shares."""
    a = a.assign(ex_date=a["ex_date"].astype(str))
    d = a[a["type"] == "dividend"].copy()
    for t, g in a[a["type"] == "split"].groupby("ticker"):
        m = d["ticker"] == t
        for ex, v in zip(g["ex_date"], g["value"]):
            if v > 0:
                d.loc[m & (d["ex_date"] < ex), "value"] /= v
    return d


def run(data_dir: str) -> dict:
    day, x, hits, info = build(data_dir)

    def cell(v):
        if isinstance(v, (float, np.floating, int, np.integer)):
            return round(float(v), 4) if np.isfinite(v) else None
        return v if isinstance(v, str) else None
    rows = {}
    out = []
    base = ["name", "sector", "industry", "close", "cap", "money"]
    listed = [(k, *v[:4], "Ideas") for k, v in S.SCREENS.items()]
    for tag, group, B in (("ma", "Averages", A), ("ti", "Indicators", T)):
        for k in B.ORDER:
            up, up_rule, down, down_rule = B.WORDS[k]
            listed += [(f"{tag}_{k}_buy", up, "buy", up_rule, B.COLUMNS, group), (f"{tag}_{k}_short", down, "short", down_rule, B.COLUMNS, group)]
    results = A.TESTED | T.TESTED
    for k, name, side, rule, cols, group in listed:
        h = hits.get(k, x.iloc[:0])
        top = h.head(SHOW)
        out.append({"id": k, "name": name, "side": side, "rule": rule, "group": group, "tested": results.get(k), "columns": cols, "count": len(h), "tickers": list(top.index)})
        for t, r in zip(top.index, top[list(dict.fromkeys(base + cols))].to_dict("records")):
            rows.setdefault(t, {}).update({c: cell(v) for c, v in r.items()})
    in_both = pd.Series([t for h in hits.values() for t in h.index]).value_counts()
    for t in rows:
        rows[t]["screens"] = int(in_both[t])
    d = {"as_of": day, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **info, "screens": out, "rows": rows}
    dest = os.path.join(data_dir, "screens.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(d, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    log = pd.concat([pd.DataFrame({"as_of": day, "screen": k, "ticker": h.index, "rank": range(1, len(h) + 1), "close": h["close"].to_numpy()}) for k, h in hits.items() if len(h)], ignore_index=True)
    path = os.path.join(data_dir, "screens_log.parquet")
    if os.path.exists(path):
        old = pd.read_parquet(path)
        log = pd.concat([old[old["as_of"] != day], log], ignore_index=True)
    log.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)
    print(f"screens {day}: {info['stocks']} stocks, {info['with_facts']} with fundamentals, {len(info['left_out'])} left out for bad prices;", {k: len(h) for k, h in hits.items()})
    return d


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")))
