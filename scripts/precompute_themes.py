# scripts/precompute_themes.py
"""Write data/themes.json for the Themes page: every year's leading themes, what they did next, and where money is going now. One API call (bitcoin).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_themes.py
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import logging
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_themes_study as study                                  # noqa: E402
from barstore import doublers as D, themes as T                                  # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402

log = logging.getLogger("themes")
FIRST, TOP, MIN_MEMBERS, MIN_DOLLARS, MIN_FIT = 1999, 5, 5, 5e6, 0.80


def bitcoin(data_dir: str) -> pd.Series:
    """Daily closes since 2010, kept in data/themes_bitcoin.parquet so a missed call only leaves it a day old."""
    path = os.path.join(data_dir, "themes_bitcoin.parquet")
    try:
        from barstore.macro import series as S
        s = S.fetch_eodhd("BTC-USD.CC", os.environ["EODHD_API_TOKEN"], start="2010-01-01").set_index("date")["value"].astype("float64")
        if len(s) > 1000:
            s.rename("close").reset_index().to_parquet(path, index=False)
            return s
    except Exception as e:                           # noqa: BLE001 — the stored copy stands in
        log.warning("bitcoin: %s", type(e).__name__)
    return pd.read_parquet(path).set_index("date")["close"] if os.path.exists(path) else pd.Series(dtype="float64")


def stand_ins(data_dir: str) -> tuple[pd.DataFrame, ...]:
    i = pd.read_parquet(os.path.join(data_dir, "macro", "industries.parquet"), columns=["level", "group", "date", "n", "index_cw", "index_ew"], filters=[("level", "==", "industry"), ("date", ">=", f"{FIRST - 1}-12-01")])
    i = i[i["group"].isin([t.industry for t in T.THEMES if t.industry])].assign(date=lambda x: x["date"].astype(str))
    n = i.pivot(index="date", columns="group", values="n")
    return tuple(i.pivot(index="date", columns="group", values=k).where(n >= MIN_MEMBERS) for k in ("index_cw", "index_ew"))


def fitting(by_size: pd.DataFrame, equal: pd.DataFrame, lines: pd.DataFrame) -> pd.DataFrame:
    """The stand-in of each industry: weighted by size if its years match the fund's, else equal weights, else none."""
    ys, out = T.yearly(lines), {}
    for t in T.THEMES:
        for p in (by_size, equal):
            if t.industry in p:
                both = pd.concat([ys[t.name], T.yearly(p[[t.industry]])[t.industry]], axis=1).dropna()
                if not t.fund or (len(both) >= 5 and both.corr().iloc[0, 1] >= MIN_FIT):
                    out[t.industry] = p[t.industry]
                    break
    return pd.DataFrame(out, index=lines.index)


def num(v, n=4):
    return round(float(v), n) if v is not None and np.isfinite(v) else None


def build(data_dir: str) -> dict:
    c, money, spy, first = study.load(data_dir)
    days, last = list(c.index), int(str(c.index[-1])[:4])
    btc = bitcoin(data_dir)
    line = {}                                        # price line by theme
    for t in T.THEMES:
        line[t.name] = (btc.reindex(sorted({*btc.index, *days})).ffill(limit=5).reindex(days) if len(btc) else pd.Series(np.nan, index=days)) if t.fund == "BTC" else c[t.fund] if t.fund else pd.Series(np.nan, index=days)
    lines = pd.DataFrame(line)
    ind = fitting(*(x.reindex(days).ffill(limit=3) for x in stand_ins(data_dir)), lines)
    ys = T.yearly(lines)
    spare = T.yearly(ind) if len(ind.columns) else pd.DataFrame()
    s_year = T.yearly(spy.to_frame("s"))["s"]
    names = sorted({x for t in T.THEMES for x in t.stocks})
    w = fast_bars.tables(data_dir, names, days[0], days[-1], days, true_dividends=True)
    stock_years = T.yearly(w["close"])
    dollars = (w["raw_close"] * w["volume"]).groupby(w["close"].index.str[:4]).median()
    grid, years = {t.name: {} for t in T.THEMES}, []
    for y in range(FIRST, last + 1):
        k = str(y)
        rows = []
        for t in T.THEMES:
            v, kind = ys.at[k, t.name] if k in ys.index else np.nan, "fund"
            if not np.isfinite(v) and t.industry in spare.columns and k in spare.index:
                v, kind = spare.at[k, t.industry], "stocks"
            if np.isfinite(v):
                rows.append((t, float(v), kind))
                grid[t.name][k] = [num(v), kind == "stocks"]
        rows.sort(key=lambda r: -r[1])

        def show(t, v, kind):
            a = T.after(lines, t.name, y, spy) if kind == "fund" else T.after(ind, t.industry, y, spy)
            led = [(x, stock_years.at[k, x]) for x in t.stocks if x in stock_years and k in stock_years.index and np.isfinite(stock_years.at[k, x]) and dollars.at[k, x] >= MIN_DOLLARS]
            return {"theme": t.name, "ret": num(v), "stand_in": kind == "stocks", "next": {n: num(z) for n, z in a["next"].items()}, "spy_next": {n: num(z) for n, z in a["spy"].items()}, "unfinished": a["unfinished"], "fall": num(a["fall"]),
                    "stocks": [{"ticker": x, "ret": num(z)} for x, z in sorted(led, key=lambda q: -q[1])[:3] if z > 0]}
        if len(rows) >= 8:
            years.append({"year": y, "spy": num(s_year[k]), "count": len(rows), "top": [show(*r) for r in rows[:TOP]], "bottom": [{"theme": t.name, "ret": num(v)} for t, v, _ in rows[-3:][::-1]]})
    out = {"as_of": days[-1], "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "years": years[::-1], "summary": summary(years, last),
           "grid": [{"theme": t.name, "group": t.group, "fund": t.fund, "opened": first.get(t.fund, "")[:7] if not t.since else t.since[:7], "years": grid[t.name]} for t in T.THEMES], "now": now(c, money, lines, spy, ys, last)}
    runs = sorted(glob.glob(os.path.join(data_dir, "lab", "runs", "*_themes.json")))
    if runs:
        with open(runs[-1]) as f:
            r = json.load(f)
        out["tests"] = [{**x, "name": T.READINGS[x["reading"]]} for x in r["tests"] if x["months"] == 12]
        out["launches"] = r["launches"]
    runs = sorted(glob.glob(os.path.join(data_dir, "lab", "runs", "*_doublers.json")))
    if runs:
        with open(runs[-1]) as f:
            r = json.load(f)
        out["stocks"] = {**{k: r[k] for k in ("from", "to", "stocks")}, "signs": [{k: v for k, v in x.items() if k != "lifts"} | {"name": D.SIGNS[x["sign"]]} for x in r["signs"]]}
    return out


def summary(years: list[dict], last: int) -> list[dict]:
    """The top five of each year afterwards, real funds and finished periods only."""
    out = []
    for n in (1, 2, 3):
        x = [(r["next"][n], r["spy_next"][n]) for y in years for r in y["top"] if not r["stand_in"] and r["next"][n] is not None and n not in r["unfinished"]]
        a, s = np.array([v[0] for v in x]), np.array([v[1] for v in x])
        out.append({"years": n, "n": len(x), "mean": num(a.mean()), "median": num(np.median(a)), "spy": num(s.mean()), "beat": num((a > s).mean()), "lost": num((a < 0).mean())})
    return out


def now(c, money, lines, spy, ys, last) -> list[dict]:
    r = {k: v.iloc[-1] for k, v in T.readings(c, money).items()}
    flow = r["money"].where(c.notna().tail(252).sum() >= 250).dropna().sort_values()
    k = max(2, round(len(flow) / 5))
    into, out_of = set(flow.index[-k:]), set(flow.index[:k])
    rows = []
    for t in T.THEMES:
        if not t.fund:
            continue
        p = lines[t.name].dropna()
        if len(p) < 70 or p.index[-1] < c.index[-5]:
            continue

        def back(n):
            return num(p.iloc[-1] / p.iloc[-1 - n] - 1) if len(p) > n else None
        rows.append({"theme": t.name, "fund": t.fund, "group": t.group, "ytd": num(ys.at[str(last), t.name]), "m1": back(21), "m3": back(63), "m6": back(126), "y1": back(252), "money": num(r["money"].get(t.fund, np.nan)) if t.fund in flow.index else None,
                     "above200": bool(p.iloc[-1] > p.tail(200).mean()) if len(p) >= 200 else None, "signal": "in" if t.fund in into else "out" if t.fund in out_of else None, "stocks": list(t.stocks)})
    return sorted(rows, key=lambda x: -(x["ytd"] if x["ytd"] is not None else -9))


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.WARNING)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", "data")
    d = build(data_dir)
    dest = os.path.join(data_dir, "themes.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(d, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)
    print(f"themes {d['as_of']}: {len(d['years'])} years, {len(d['now'])} themes now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
