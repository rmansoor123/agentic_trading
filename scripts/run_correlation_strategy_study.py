# scripts/run_correlation_strategy_study.py
"""Strategies built on correlation. Spec docs/superpowers/specs/2026-12-25-correlation-strategies-design.md

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_correlation_strategy_study.py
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
from barstore.lab import bad_prices as B, fast_bars, trade_plans as P   # noqa: E402
from barstore.lab.panel import load_benchmark, market_regime      # noqa: E402
from barstore.lab.verdict import judge                            # noqa: E402
from barstore.macro import correlation as X, relative as V        # noqa: E402
from barstore.macro.etfs import BY_INDUSTRY, ETFS                 # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
import run_trade_plan_study as T                                  # noqa: E402

DATA = T.DATA


def put(out: dict, name: str, s: pd.Series, h: int, regime: pd.Series, **extra) -> None:
    s = s.dropna()
    if len(s) < 300:
        out[f"{name}/{h}"] = {"days": len(s), "passed": False}
        return print(f"{name:36s} {h}d only {len(s)} days")
    v, mid = judge(s, h, regime), len(s) // 2
    halves = [float(s.iloc[:mid].mean()), float(s.iloc[mid:].mean())]
    r = out[f"{name}/{h}"] = {"mean": float(s.mean()), "t": float(v.t), "days": len(s), "periods": v.positive_periods, "up": float(v.up_mean), "down": float(v.down_mean), "halves": halves,
                              "passed": bool(v.passed and min(halves) > 0), **extra}
    print(f"{name:36s} {h:3d}d mean {r['mean']:+.3%} t {r['t']:+.1f} {r['periods']}/5 up {r['up']:+.3%} dn {r['down']:+.3%} halves {halves[0]:+.3%} {halves[1]:+.3%} days {len(s)} {extra or ''} {'PASS' if r['passed'] else ''}", flush=True)


def forward(w: dict, h: int) -> pd.DataFrame:
    return w["close"].shift(-h) / w["open"].shift(-1) - 1


def main() -> int:
    t0, out = time.time(), {}
    spy = load_benchmark(BarStore(DATA), "2005-01-01", "2026-12-31").drop_duplicates("date").set_index("date")
    regime = market_regime(spy.reset_index())
    days = list(spy.index)
    w = fast_bars.tables(DATA, ETFS, days[0], days[-1], days)
    ok = (w["raw_close"] * w["volume"]).rolling(20, min_periods=20).mean() >= 10e6
    ok &= (ok.index >= "2006-01-01")[:, None]
    c, m = w["close"], spy["close"]
    r, rm = c.pct_change(fill_method=None), m.pct_change(fill_method=None)
    sf = {h: spy["close"].shift(-h) / spy["open"].shift(-1) - 1 for h in (5, 10, 21, 63)}

    legs = {h: {"pair": [], "buy": [], "short": []} for h in (5, 10, 21)}
    O, C = w["open"], c
    names, pairs, n_signals = list(c), 0, 0
    fw = {h: forward(w, h) for h in legs}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            z, cor = V.stretch(c[a], c[b])
            both = ok[a] & ok[b] & cor.between(V.MIN_CORR, V.MAX_CORR)
            hit = both & (z.abs() >= V.OPEN_Z)
            pairs, n_signals = pairs + bool(hit.any()), n_signals + int(hit.sum())
            if not hit.any():
                continue
            side = -np.sign(z[hit])                  # A rich: short A, buy B
            for h in legs:
                fa, fb = fw[h].loc[hit, a], fw[h].loc[hit, b]
                cheap, rich = fa.where(side > 0, fb), fb.where(side > 0, fa)
                legs[h]["pair"].append(cheap - rich)
                legs[h]["buy"].append(cheap - sf[h][hit])
                legs[h]["short"].append(sf[h][hit] - rich)
    for h, g in legs.items():
        mean = {k: pd.concat(v).groupby(level=0).mean().sort_index() for k, v in g.items()}
        allp = pd.concat(g["pair"]).dropna()
        put(out, "R1 pairs", mean["pair"], h, regime, buy_vs_spy=round(float(mean["buy"].mean()), 5), short_vs_spy=round(float(mean["short"].mean()), 5), win=round(float((allp > 0).mean()), 3), n=len(allp), worst=round(float(allp.min()), 3))
    print(f"{pairs} pairs, {n_signals} signal days ({time.time() - t0:.0f}s)", flush=True)

    cor252, beta252 = X.against(r, rm, 252)
    cor21, _ = X.against(r, rm, 21)
    resid = r.sub(beta252.shift(1).mul(rm, axis=0))
    mom = (resid.shift(21).rolling(231).mean() / resid.shift(21).rolling(231).std()).where(ok)
    rk = mom.rank(axis=1, pct=True).where(mom.notna().sum(axis=1) >= 15, axis=0)
    own21 = (c / c.shift(21) - 1) - beta252.mul(m / m.shift(21) - 1, axis=0)
    away = ok & (cor21 <= cor252 - V.AWAY)
    for h in (10, 21, 63):
        f = forward(w, h).where(ok)
        rel = f.sub(f.mean(axis=1), axis=0)
        if h >= 21:
            put(out, "R3 residual momentum, buy", rel.where(rk > 0.8).mean(axis=1), h, regime)
            put(out, "R3 residual momentum, short", -rel.where(rk <= 0.2).mean(axis=1), h, regime)
        if h <= 21:
            put(out, "R4 broke away up, buy", rel.where(away & (own21 > 0)).mean(axis=1), h, regime)
            put(out, "R4 broke away down, short", -rel.where(away & (own21 < 0)).mean(axis=1), h, regime)
    print(f"ETFs done {time.time() - t0:.0f}s", flush=True)

    sw, sspy = T.load("2013-06-01", "2026-12-31")
    sok = P.eligible(sw)
    sok &= (sok.index >= "2014-01-01")[:, None]
    sec = pd.read_parquet(os.path.join(DATA, "securities.parquet"), columns=["ticker", "industry"]).drop_duplicates("ticker").set_index("ticker")["industry"]
    d = list(sspy.index)
    ew = {k: v.reindex(d) for k, v in w.items()}
    fund = pd.Series({t: BY_INDUSTRY.get(sec.get(t)) for t in sw["close"]}).dropna()
    fund = fund[fund.isin(ew["close"].columns)]
    score = V.s_scores(sw["close"][fund.index].pct_change(fill_method=None), ew["close"].pct_change(fill_method=None)[fund].set_axis(fund.index, axis=1))
    score = score.where(sok[fund.index])
    acts = B.split_dates(pd.read_parquet(os.path.join(DATA, "corporate_actions.parquet")))
    print(f"{len(fund)} stocks with an ETF ({time.time() - t0:.0f}s)", flush=True)
    for h in (5, 10):
        ef = forward(ew, h)[fund].set_axis(fund.index, axis=1)
        for label, side, sig in (("buy", 1, score <= -V.ENTER_S), ("short", -1, score >= V.ENTER_S)):
            x = sig.stack()
            x = x[x].index
            ti, ji = sig.index.get_indexer(x.get_level_values(0)), sw["close"].columns.get_indexer(x.get_level_values(1))
            tr = pd.DataFrame({"t": ti, "j": ji, "k": h})
            tr = T.drop_bad(tr[tr["t"] + h < len(d)], sw, acts)
            stock = (sw["close"].to_numpy()[tr["t"] + h, tr["j"]] / sw["open"].to_numpy()[tr["t"] + 1, tr["j"]] - 1)
            etf = ef.to_numpy()[tr["t"], fund.index.get_indexer(sw["close"].columns[tr["j"]])]
            net = pd.Series(np.clip(side * (stock - etf), -1, 1), index=np.asarray(d)[tr["t"]]).dropna()
            put(out, f"R2 stock against its ETF, {label}", net.groupby(level=0).mean().sort_index(), h, regime, n=len(net), win=round(float((net > 0).mean()), 3), vs_spy=round(float(np.nanmean(side * (stock - sf[h].reindex(d).to_numpy()[tr["t"]]))), 5))
    with open(os.path.join(DATA, "lab", "runs", f"{days[-1]}_correlation_strategies.json"), "w") as fh:
        json.dump({"end": days[-1], "tests": out}, fh, indent=1)
    print(f"done {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
