# scripts/precompute_waves.py
"""Write data/waves.json: every stock's waves in five lengths, the stage, what carried it and the range of outcomes; the same for industries, themes and funds.
Stored data only, no API calls. The rules are in src/barstore/waves.py.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_waves.py
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import movers, plan as P, waves as W                  # noqa: E402
from barstore.lab import fast_bars                                  # noqa: E402
from barstore.system import leads as L                              # noqa: E402
from precompute_focus import _TAIL                                  # noqa: E402
from precompute_system import MORE, num                             # noqa: E402
from barstore import themes                                         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_GROUP, MIN_THEME = 8, 4
FUNDS = {"QQQ": "Nasdaq 100", "IWM": "Small companies", "MDY": "Mid-size companies", "RSP": "S&P 500, equal weights", "XLK": "Technology", "XLC": "Communication", "XLY": "Consumer goods and leisure", "XLP": "Everyday goods", "XLE": "Energy",
         "XLF": "Financials", "XLV": "Health care", "XLI": "Industrials", "XLB": "Materials", "XLRE": "Real estate", "XLU": "Utilities", "SMH": "Semiconductors", "IGV": "Software", "XBI": "Biotech", "KRE": "Regional banks", "XHB": "Homebuilders",
         "GLD": "Gold", "SLV": "Silver", "CPER": "Copper", "USO": "Oil", "UNG": "Natural gas", "TLT": "Long US bonds", "HYG": "Risky company bonds", "UUP": "US dollar", "IBIT": "Bitcoin", "EFA": "Developed markets", "EEM": "Emerging markets", "EWJ": "Japan", "FXI": "China"}


def run(data_dir: str) -> dict:
    t0 = time.time()
    secs = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "type", "industry", "market_cap"]).drop_duplicates("ticker").set_index("ticker")
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date"], filters=[("ticker", "==", "SPY")])
    days = sorted(b["date"].astype(str))[-W.HISTORY:]
    lists = {t.name: list(t.stocks) for t in themes.THEMES} | {k: v.split() for k, v in MORE.items()}
    want = sorted({*secs.index[secs["type"].eq("common")], *(t for v in lists.values() for t in v if t in secs.index), *FUNDS} | {"SPY"})
    w = fast_bars.tables(data_dir, want, days[0], days[-1], days, true_dividends=True)
    traded, as_of = w["close"].where(w["volume"] > 0), days[-1]
    price, dollars = w["raw_close"].iloc[-1], (w["raw_close"] * w["volume"]).rolling(20, min_periods=15).median().iloc[-1]
    ok = (price >= L.MIN_PRICE) & (dollars >= L.MIN_DOLLARS) & traded.iloc[-1].notna()
    funds = [t for t in FUNDS if t in traded and traded[t].iloc[-1] > 0]
    stocks = [t for t in traded.columns if t != "SPY" and ok[t] and t not in FUNDS]
    cols = stocks + funds
    c, spy = traded[cols].ffill(limit=3), traded["SPY"].ffill()
    m = W.measure(c, spy)
    way, stage = W.stages(m, c, w["volume_even"][cols])
    table, n = W.odds_table(), len(c)
    r, mk = c.pct_change(fill_method=None), spy.pct_change(fill_method=None)
    beta = (r.mul(mk, axis=0).rolling(252, min_periods=200).mean() - r.rolling(252, min_periods=200).mean().mul(mk.rolling(252).mean(), axis=0)).div(mk.rolling(252).var(), axis=0).clip(-1, 4)
    ab = r.sub(beta.shift(1).mul(mk, axis=0)).fillna(0)
    industry = secs["industry"].reindex(cols).fillna("")
    members = {k: list(v) for k, v in industry[stocks].groupby(industry[stocks]).groups.items() if k and len(v) >= 5}
    inside = {k: [t for t in v if t in set(stocks)] for k, v in lists.items()}
    teams: dict[str, list] = {}
    for g, v in [*members.items(), *((k, v) for k, v in inside.items() if len(v) >= 5)]:
        for t in v:
            teams.setdefault(t, []).append((g, v))
    e = pd.read_parquet(os.path.join(data_dir, "earnings.parquet"), filters=[("report_date", ">=", days[0])])
    reports: dict[str, list[str]] = {}
    for t, d in movers.earnings_sessions(e[e["ticker"].isin(stocks) & e["actual"].notna()], days):
        reports.setdefault(t, []).append(d)
    held = {t for t in stocks if P.pinned(c[t].tail(12))}
    name = lambda t: FUNDS.get(t) or _TAIL.sub("", str(secs["name"].get(t) or t)).strip(" ,-")

    def row(j: int, t: str) -> dict:
        bands = {}
        for k in W.BANDS:
            x, size = m[k], int(m[k]["length"][-1, j])
            if size:
                bands[k] = {"wave": int(x["wave"][-1, j]), "z": num(x["z"][-1, j], 1), "days": size, "ret": num(c[t].iloc[-1] / c[t].iloc[-1 - size] - 1, 3), "extra": num(x["abnormal"][-1, j], 3)}
        live = [k for k in ("medium", "long", "swing", "short") if bands.get(k, {}).get("wave") == way[-1, j] and way[-1, j]]
        out = {"t": t, "n": name(t), "i": industry[t] or None, "c": num((secs["market_cap"].get(t) or np.nan) / 1e9, 1), "p": num(price[t], 2), "way": int(way[-1, j]), "stage": W.STAGES[stage[-1, j]] if stage[-1, j] >= 0 else None,
               "bands": bands, "main": live[0] if live else None, "odds": W.odds(table, float(m["sd"][t].iloc[-1])), "held": t in held}
        if live:
            size, days_in = bands[live[0]]["days"], None
            path = c[t].iloc[-1 - size:]
            total = float(ab[t].iloc[-size:].sum())
            jumps = float(ab[t].loc[[d for d in reports.get(t, []) if d > path.index[0]]].sum())
            best, group = None, 0.0                                   # the industry or theme that moved most in this direction over the same days
            for g, v in teams.get(t, []):
                x = float(ab[[p for p in v if p != t]].iloc[-size:].sum().mean())
                if x * way[-1, j] > group * way[-1, j]:
                    best, group = g, x
            back = float((path / path.cummax() - 1).min()) if way[-1, j] > 0 else float((path / path.cummin() - 1).max())
            out |= {"start": str(path.index[0]), "eff": num(m[live[0]]["eff"][-1, j], 2), "back": num(back, 3), "driver": W.driver(total, jumps, group) if t in stocks else None,
                    "parts": {"total": num(total, 3), "earnings": num(jumps, 3), "industry": num(group, 3), "group": best}, "chart": [round(float(v), 4) for v in path.dropna().iloc[:: max(1, size // 60)]]}
        return out
    rows = [row(j, t) for j, t in enumerate(cols)]
    at = {t: i for i, t in enumerate(cols)}

    def group(k: str, kind: str, names: list[str]) -> dict:
        i = [at[t] for t in names]
        share = lambda band, s: num(float((m[band]["wave"][-1, i] == s).mean()), 2)
        was = lambda band, s: num(float((m[band]["wave"][-22, i] == s).mean()), 2)
        return {"name": k, "kind": kind, "n": len(names), "members": names, "bands": {x: {"up": share(x, 1), "down": share(x, -1), "up_before": was(x, 1), "down_before": was(x, -1)} for x in W.BANDS}}
    groups = [group(k, "industry", v) for k, v in members.items() if len(v) >= MIN_GROUP] + [group(k, "theme", v) for k, v in inside.items() if len(v) >= MIN_THEME]
    out = {"as_of": as_of, "stocks": [x for x in rows[:len(stocks)] if x["stage"] or any(b["wave"] for b in x["bands"].values())], "followed": len(stocks), "funds": rows[len(stocks):], "groups": groups,
           "record": {"hold": table["hold"], "stages": table["stages"], "checked": table["checked"]}}
    dest = os.path.join(data_dir, "waves.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
    count = pd.Series([f"{x['stage']} {'up' if x['way'] > 0 else 'down'}" for x in out["stocks"] if x["stage"]]).value_counts().to_dict()
    print(f"waves {as_of}: {len(stocks)} stocks, {len(out['stocks'])} in a wave; {count}; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
