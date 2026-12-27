# scripts/precompute_portfolio.py
"""Write data/portfolio.json for the Portfolio management page: the nine RK indices, their record and what they hold.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_portfolio.py

Holdings are chosen at each month's last close by run_rk_bands' own code and kept in data/rk/live.parquet. The tested history comes from the newest *_bands files."""
from __future__ import annotations

import datetime as dt
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_rk_bands as study                                      # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402
from barstore.rk import bands as B, pool as P, portfolio as F     # noqa: E402

FUNDS = ("SPY", "MDY", "IWM", "SPMO")
NAMES = {"index": "Four-part score", "momentum": "Momentum only", "worst": "Lowest scores (short side)"}


def sessions_from(data_dir: str, start: str) -> list[str]:
    return sorted(pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["date"], filters=[("ticker", "==", "SPY"), ("date", ">=", start)])["date"].astype(str).unique())


def decide(data_dir: str, day: str, journal: pd.DataFrame) -> pd.DataFrame:
    """The holdings of every index at the close of `day`, given what each held before."""
    since = (dt.date.fromisoformat(day) - dt.timedelta(days=560)).isoformat()
    p, _, spy, secs, known = study.load(data_dir, since)
    ch = study.Chooser(p, spy, secs, known)
    i, plans = ch.days.index(day), {}
    last = journal[journal["decided"] == journal["decided"].max()]
    for b in B.BANDS:
        names, x, c, s = ch.pools(i)[b.name]
        if len(names) < 1.5 * max(b.sizes):
            raise RuntimeError(f"{b.name}: only {len(names)} stocks to choose from on {day}")
        for kind, score, weighting in ch.scores(i, names, x, c, s):
            for n in b.sizes if kind in B.LIVE else ():
                k = f"{b.name}-{n}", kind
                held = set(last.loc[(last["index"] == k[0]) & (last["kind"] == kind), "ticker"])
                plans[k] = B.hold(score, c, s, n, held, weighting).to_dict()
    return F.journal_rows(day, plans)


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return round(float(x), 5) if np.isfinite(x) else None
    return x


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", "data")
    stem = sorted(glob.glob(os.path.join(data_dir, "rk", "*_bands.json")))[-1][:-5]
    with open(stem + ".json") as f:
        tested = json.load(f)
    history, path = pd.read_parquet(stem + "_daily.parquet"), os.path.join(data_dir, "rk", "live.parquet")
    if os.path.exists(path):
        journal = pd.read_parquet(path)
    else:
        journal = F.journal_rows(tested["decided"], {(i, k): w for i, x in tested["indexes"].items() for k, w in x["members"].items()})
        journal.to_parquet(path, index=False)
    start = journal["decided"].min()
    days = sessions_from(data_dir, (dt.date.fromisoformat(start) - dt.timedelta(days=150)).isoformat())
    day = F.due(days, journal["decided"].max())
    if day:
        journal = F.add(journal, decide(data_dir, day, journal))
        journal.to_parquet(path + ".tmp", index=False)
        os.replace(path + ".tmp", path)
    w = fast_bars.tables(data_dir, sorted({*journal["ticker"], *FUNDS}), days[0], days[-1], days, true_dividends=True)
    ret = P.clean_returns(P.Prices(w["close"], w["raw_close"], w["raw_close"] * w["volume"]))
    funds = {f: pd.concat([history[f].dropna(), ret[f][ret.index > history.index[-1]]]) for f in FUNDS}
    secs = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "sector"]).drop_duplicates("ticker").set_index("ticker")
    decided = journal["decided"].max()
    earlier = sorted(journal["decided"].unique())[:-1]
    out = {"as_of": days[-1], "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "decided": decided, "live_from": F.LIVE_FROM, "versions": NAMES, "indexes": [], "funds": {}}
    for b in B.BANDS:
        for n in b.sizes:
            name, versions = f"{b.name}-{n}", {}
            for kind in B.LIVE:
                mine = journal[(journal["index"] == name) & (journal["kind"] == kind)]
                r = F.go_on(history[f"{name}|{kind}"], mine, ret)
                h = F.holdings(mine[mine["decided"] == decided].set_index("ticker")["weight"], ret, decided)
                before = set(mine.loc[mine["decided"] == earlier[-1], "ticker"]) if earlier else set(tested["indexes"][name]["before"][kind])
                rows = [{"ticker": t, "name": str(secs["name"].get(t, "")).split(" - ")[0], "sector": secs["sector"].get(t) or "Other", "weight": v.weight, "since": v.since, "new": t not in before} for t, v in h.iterrows()]
                versions[kind] = {**F.figures(r, funds[b.fund]), "t": tested["indexes"][name]["results"][kind]["pool"]["t"], "passed": tested["indexes"][name]["results"][kind]["passed"], "curve": F.curve(r), "members": rows, "left": sorted(before - set(h.index))}
                out["funds"].setdefault(b.fund, F.curve(funds[b.fund].reindex(r.index)))
            out["indexes"].append({"id": name, "band": b.name, "stocks": n, "fund": b.fund, "low": b.low, "high": b.high if np.isfinite(b.high) else None, "flattered": tested["indexes"][name]["flattered"], "versions": versions})
    dest = os.path.join(data_dir, "portfolio.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(clean(out), f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"portfolio {out['as_of']}: {len(out['indexes'])} indices, holdings of {decided}{', chosen tonight' if day else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
