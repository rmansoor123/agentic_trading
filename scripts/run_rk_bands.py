# scripts/run_rk_bands.py
"""RK Large, Mid and Small: spec docs/superpowers/specs/2026-12-26-rk-bands-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_rk_bands.py [--check]

Writes data/rk/<last session>_bands.json and _bands_daily.parquet. `--check` only asks whether each pool follows its fund."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import sessions                                     # noqa: E402
from barstore.lab import fast_bars                                # noqa: E402
from barstore.rk import bands as B, index as X, pool as P         # noqa: E402
from barstore.rk.scorecard import against, annual, scorecard               # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402

LOAD_FROM, START, HALF, FOLLOW = "2007-06-01", "2009-01-01", "2018-01-01", 0.95
RIVALS = {"RK-LRG": "SPMO"}                    # a fund that already picks by momentum: beat it too, since late 2015
FLATTERED = 0.03                               # a pool this far ahead of its fund a year holds stocks nobody could have known to hold


def load(data_dir: str, since: str = LOAD_FROM):
    def read(name, **k):
        return pd.read_parquet(os.path.join(data_dir, name), **k)
    secs = read("securities.parquet").drop_duplicates("ticker").set_index("ticker")
    facts, homes = read("fundamentals/facts.parquet").set_index("ticker"), read("rk/homes.parquet").set_index("ticker")["home"]
    home = homes.reindex(facts.index).fillna("")
    mine = facts.index[facts["currency"].eq("USD") & (home.str.startswith("Domestic") | (home.eq("") & facts["country"].eq("US")))]
    secs = secs.loc[secs.index.isin(mine) & secs["type"].eq("common") & P.is_common(secs["name"])]
    dates = read("bars.parquet", columns=["ticker", "date"], filters=[("date", ">=", since)])
    cov = sessions.session_coverage(dates)
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.astype(str))
    names = [t for t in secs.index if t not in P.EXCLUDED]
    w = fast_bars.tables(data_dir, names, days[0], days[-1], days, true_dividends=True)
    split = pd.DataFrame(1.0, index=w["close"].index, columns=w["close"].columns)
    a = read("corporate_actions.parquet", filters=[("type", "==", "split")])
    for t, ex, v in zip(a["ticker"], a["ex_date"].astype(str), a["value"].astype(float)):
        if t in split.columns and v > 0 and ex <= days[-1]:
            split.loc[split.index < ex, t] /= v
    p = P.Prices(w["close"], w["raw_close"] * split, w["raw_close"] * w["volume"])
    store = BarStore(data_dir)
    fund = pd.DataFrame({b.fund: store.history(b.fund, days[0], days[-1], as_of=days[-1]).drop_duplicates("date").set_index("date")["close"] for b in B.BANDS} | {f: store.history(f, days[0], days[-1], as_of=days[-1]).drop_duplicates("date").set_index("date")["close"] for f in RIVALS.values()}).reindex(days).ffill()
    spy = store.history("SPY", days[0], days[-1], as_of=days[-1], adjusted=False).drop_duplicates("date").set_index("date")["close"].reindex(days).ffill()
    return p, fund, spy, secs, B.statements(read("fundamentals/quarters.parquet"))


class Chooser:
    """Everything a month's choice needs, so the test and the live record choose by the same code."""

    def __init__(self, p, spy, secs, known):
        self.p, self.spy, self.known = p, spy, known
        self.ret = P.clean_returns(p)
        self.level, self.days = P.levels(p, self.ret), list(p.close.index)
        self.dollars = p.dollar_volume.rolling(63, min_periods=42).median()
        self.old = p.close.notna().rolling(P.MIN_HISTORY, min_periods=1).sum() >= P.MIN_HISTORY * 0.98
        self.company, self.sector = P.company_of(secs.reset_index()), secs["sector"].replace("", np.nan).fillna("(none)")

    def pools(self, i: int) -> dict:
        """{band: (names, statements, market cap, sector)} at the close of row i."""
        p, x = self.p, B.public_at(self.known, self.days[i])
        x = x[x.index.isin(p.close.columns)]
        price = p.split_close.iloc[i].reindex(x.index)
        cap, dv = price * x["shares"], self.dollars.iloc[i].reindex(x.index)
        fine = self.old.iloc[i].reindex(x.index) & self.level.iloc[i - 252].reindex(x.index).notna() & (p.close.iloc[i].reindex(x.index) > 0)
        best = dv.where(fine).groupby(self.company.reindex(x.index)).rank(ascending=False, method="first") == 1    # one share class a company
        out = {}
        for b in B.BANDS:
            names = B.in_band(b, cap.where(fine & best), price, dv, self.spy.iloc[i] / self.spy.iloc[-1])
            out[b.name] = (names, x, cap[names], self.sector.reindex(names))
        return out

    def scores(self, i: int, names, x, c, s) -> list[tuple[str, pd.Series, str]]:
        """(kind, score, weighting) of every version of an index."""
        part = B.parts(x.loc[names], c, X.scores_at(self.level, self.ret, i, names)["momentum"], s)
        total = part[list(B.PARTS)].mean(axis=1)
        return [("index", total, "cap"), ("equal weights", total, "equal"), ("worst", 1 - total, "cap"), *[(k, part[k], "cap") for k in B.PARTS]]


def build(p, spy, secs, known, check: bool) -> tuple[pd.DataFrame, dict, dict]:
    """(stock returns, {(band, variant): {row: weights}}, {band: {day: stocks in the pool}})."""
    ch = Chooser(p, spy, secs, known)
    first = P.month_ends([d for d in ch.days if d < START])[-1]
    plans: dict = {}
    sizes: dict = {b.name: {} for b in B.BANDS}
    for d in (x for x in P.month_ends(ch.days) if x >= first and x != ch.days[-1]):
        i = ch.days.index(d)
        pools = ch.pools(i)
        for b in B.BANDS:
            names, x, c, s = pools[b.name]
            sizes[b.name][d] = len(names)
            plans.setdefault((b.name, "pool", 0), {})[i] = B.pool_weights(c)
            if check:
                continue
            for kind, score, weighting in ch.scores(i, names, x, c, s):
                for n in b.sizes:
                    before = plans.setdefault((b.name, kind, n), {})
                    held = set(before[max(before)].index) if before else set()
                    before[i] = B.hold(score, c, s, n, held, weighting)
    return ch.ret, plans, sizes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    data_dir, t0 = os.environ.get("BARSTORE_DATA_DIR", "data"), time.time()
    p, fund, spy, secs, known = load(data_dir)
    ret, plans, sizes = build(p, spy, secs, known, a.check)
    funds = fund.pct_change(fill_method=None)
    series = {k: X.index_returns(ret, v) for k, v in plans.items()}
    print(f"{p.close.shape[1]} stocks to {p.close.index[-1]} ({time.time() - t0:.0f}s)")
    ok, checks = True, {}
    for b in B.BANDS:
        r, f = series[b.name, "pool", 0], funds[b.fund]
        c = float(r.corr(f.reindex(r.index)))
        checks[b.name] = {"follows": c, "pool": annual(r), "fund": annual(f.reindex(r.index).dropna()), "stocks": {d: n for d, n in sizes[b.name].items() if d[5:7] == "12"}}
        ok &= c >= FOLLOW
        print(f"{b.name}: pool follows {b.fund} {c:.3f}, {annual(r):.1%} a year against {checks[b.name]['fund']:.1%}; stocks {list(checks[b.name]['stocks'].values())}")
    if a.check:
        return 0
    if not ok:
        raise SystemExit("a pool does not follow its fund: fix the data first")
    out = {"end": p.close.index[-1], "check": checks, "decided": p.close.index[max(plans[B.BANDS[0].name, "pool", 0])], "indexes": {}}
    for b in B.BANDS:
        f, pool = funds[b.fund], series[b.name, "pool", 0]
        flattered = checks[b.name]["pool"] - checks[b.name]["fund"] > FLATTERED
        for n in b.sizes:
            mine = {}
            for (band, kind, size), r in series.items():
                if band != b.name or size != n:
                    continue
                s = scorecard(r, f, f, pool)
                s["halves"] = [annual(r[m]) - annual(pool[m]) for m in (r.index < HALF, r.index >= HALF)]
                s["passed"] = bool(s["passed"] and min(s["halves"]) > 0 and not flattered)
                mine[kind], v = s, s["spy"]
                if b.name in RIVALS:
                    both = pd.concat([r, funds[RIVALS[b.name]]], axis=1).dropna()
                    s["rival"] = {"fund": RIVALS[b.name], "from": both.index[0], "annual": annual(both.iloc[:, 0]), "rival_annual": annual(both.iloc[:, 1]), **against(both.iloc[:, 0], both.iloc[:, 1])}
                print(f"  {b.name}-{n} {kind:13s} {s['annual']:+.1%} a year, {b.fund} {s['spy_annual']:+.1%} | months {v['months_beat']:.0%} years {v['years_beat']:.0%} IR {v['ir']:+.2f} | vs pool {s['pool']['excess']:+.1%} t {s['pool']['t']:+.1f} "
                      f"halves {s['halves'][0]:+.1%} {s['halves'][1]:+.1%} | fall {s['drawdown']:.0%} vs {s['spy_drawdown']:.0%} {'PASS' if s['passed'] else ''}{' flattered' if flattered else ''}"
                      + (f" | since {s['rival']['from'][:7]} {s['rival']['annual']:+.1%} vs {s['rival']['fund']} {s['rival']['rival_annual']:+.1%}" if "rival" in s else ""))

            def now(kind, back=1):
                x = plans[b.name, kind, n]
                return x[sorted(x)[-back]].sort_values(ascending=False).round(6).to_dict()
            out["indexes"][f"{b.name}-{n}"] = {"band": b.name, "stocks": n, "fund": b.fund, "flattered": flattered, "results": mine, "members": {k: now(k) for k in B.LIVE}, "before": {k: list(now(k, 2)) for k in B.LIVE}}
    stem = os.path.join(data_dir, "rk", f"{out['end']}_bands")
    pd.DataFrame({f"{k[0]}-{k[2]}|{k[1]}": v for k, v in series.items()} | {f: funds[f] for f in funds}).loc[START:].to_parquet(stem + "_daily.parquet")
    with open(stem + ".json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"done {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
