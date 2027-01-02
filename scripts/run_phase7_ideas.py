"""Hypotheses A to E, ranges and sizes of phase 7 (run_phase7.py calls these)."""
import json
import multiprocessing as mp
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.alpha import board as B, engines as E
from barstore.lab import evidence as V, execution as X
from barstore.quant import study as Y
from barstore.trade import follow as F, portfolio as P, rules as R, study as Z
from barstore.trade.world import World
from run_phase7_study import load

WHOLE = {"early": ("2017-01-01", "2020-12-31"), "late": ("2021-01-01", "2099-01-01")}
dump = lambda out, n, x: Path(out, f"{n}.json").write_text(json.dumps(x, allow_nan=False, default=float))
cut3 = lambda r: {p: Z.cut(r.get(p)) for p in Z.PAIR}


def periods(day):
    return {"early": day <= "2020-12-31", "late": day >= "2021-01-01"}


def gather(W, root, quant, six, out, say):
    """Every stock and day that could be traded, with what the ideas need: OUT/all.parquet."""
    import run_phase7 as M
    from barstore.quant import model as L
    large = {h: pd.read_parquet(Path(quant) / f"wave_scores_{h}.parquet", columns=["sid", "date", "move"]) for h in M.HOLDS}
    got = []
    for y in range(L.FIRST, 2027):
        z = M.year(root, quant, six, y, {h: v[v["date"].str[:4] == str(y)] for h, v in large.items()})
        cap = pd.read_parquet(Path(root) / f"features/{y}.parquet", columns=["sid", "date", "cap"]).sort_values(["date", "sid"], kind="stable", ignore_index=True)
        M.same(z, cap)
        z = z.assign(cap=cap["cap"], t=[W.day[d] for d in z["date"]], j=[W.pos[x] for x in z["ticker"]], sd=np.nan)
        z["sd"] = W["sd"][z["t"], z["j"]]
        got.append(z[["sid", "date", "t", "j", "sd", "dollars", "vol_21", "si", "sector", "beta", "cap", "momentum", "residual", "drift", "r_126", "m_spy_200", "e_age", "e_beat", "e_move", "s_63", *[f"{k}_dir" for k in E.NAMES], "squeeze_move", *[f"large_{h}" for h in M.HOLDS]]])
    q = pd.concat(got, ignore_index=True)
    for c in q.select_dtypes("float64"):
        q[c] = q[c].astype("float32")
    q.to_parquet(Path(out) / "all.parquet", index=False)
    say("all", q.shape)


def everybody(out, *cols):
    return pd.read_parquet(Path(out) / "all.parquet", columns=["sid", "date", "t", "j", "sd", "dollars", "vol_21", "si", *cols])


def compare(z: dict, base: str, day, h, per) -> dict:
    """{plan: what it made, and against the base}"""
    return {n: {"made": Z.made(a, day, h, per), "better": None if n == base else cut3(Z.better(a["net"], z[base]["net"], day, h, per))} for n, a in z.items()}


def breakouts(out, h, _, say):
    W, q = World.load(Path(out) / "world"), everybody(out, "sector")
    t, j = q["t"].to_numpy(int), q["j"].to_numpy(int)
    res, both = {"h": h, "sides": {}}, {}
    vol = pd.DataFrame(W["volume"])
    usual = vol.shift(1).rolling(50, min_periods=30).mean().to_numpy("float32")
    for side, w in ((1, "buy"), (-1, "short")):
        top = W["hi20"] if side > 0 else W["lo20"]
        x = np.zeros((W.T, W.N), bool)
        with np.errstate(all="ignore"):
            x[1:] = (side * (W["close"][1:] - top[:-1]) > 0) & (W["volume"][1:] >= 1.5 * usual[1:])
        k = np.vstack([np.zeros((1, W.N), "i4"), np.cumsum(x, 0, dtype="i4")])
        first = x[t, j] & (k[t, j] == k[np.maximum(t - 5, 0), j])
        b = q[first].reset_index(drop=True)
        day, per = b["date"].to_numpy(str), periods(b["date"].to_numpy(str))
        plans = {"now": R.ENTRY_TRIALS["now"], **R.BREAK_TRIALS, **{k_: R.ENTRY_TRIALS[k_] for k_ in ("confirm", "retest", "base", "pullback", "price")}}
        z = {n: Z.table(W, b, h, side, p) for n, p in plans.items()}
        keep = Z.table(W, b, h, side, R.HELD)
        u = b["sd"].to_numpy(float) * h ** .5
        end, best, far = keep["ret"].to_numpy(float), keep["mfe"].to_numpy(float), keep["mae"].to_numpy(float)
        real, false = best >= 1.5 * u, (best < .75 * u) & (far <= -.5 * u)
        res["sides"][w] = {"n": len(b), "plans": compare(z, "now", day, h, per), "waiting": {n: {p: Z.waiting(z["now"], a, per[p]) for p in Z.PAIR} for n, a in z.items() if n != "now"}, "real": round(float(real.mean()), 4), "false": round(float(false.mean()), 4),
                           "taken": {n: {"real": round(float((a["entry"] == F.OPENED)[real].mean()), 4), "false": round(float((a["entry"] == F.OPENED)[false].mean()), 4)} for n, a in z.items()}}
        both[side] = (z, day)
        say(h, w, len(b))
    day = np.r_[both[1][1], both[-1][1]]
    res["both"] = {n: cut3(Z.better(np.r_[both[1][0][n]["net"], both[-1][0][n]["net"]], np.r_[both[1][0]["now"]["net"], both[-1][0]["now"]["net"]], day, h, periods(day))) for n in both[1][0] if n != "now"}
    dump(out, f"breakouts_{h}", res)
    say(res["both"])


def waves(out, h, _, say):
    W, q = World.load(Path(out) / "world"), everybody(out, f"large_{h}")
    q = q[q[f"large_{h}"] >= .6].reset_index(drop=True)
    t, j, res, pool = q["t"].to_numpy(int), q["j"].to_numpy(int), {"h": h, "type": B.TYPES[h], "sides": {}}, {"ignite": [], "tired": []}
    for side, w in ((1, "buy"), (-1, "short")):
        st = np.asarray(W[f"{B.WAVE[h]}_{'up' if side > 0 else 'dn'}"])
        now, was = st[t, j], st[np.maximum(t - 1, 0), j]
        o = {}
        for i, name in enumerate(B.STATES):
            if i == 0:
                continue
            m = (now == i) & (was != i)
            b = q[m].reset_index(drop=True)
            day = b["date"].to_numpy(str)
            per = periods(day)
            z = {n: Z.table(W, b, h, side, p) for n, p in (("held", R.HELD), ("usual", R.USUAL), ("now", R.ENTRY_TRIALS["now"]), *[(f"entry {k}", R.ENTRY_TRIALS[k]) for k in ("breakout", "retest", "pullback", "base", "confirm", "price")], *[(f"exit {k}", R.EXIT_TRIALS[k]) for k in ("target", "lock", "trend", "tired", "fade")],
                                                         *[(f"stop {k}", R.STOP_TRIALS[k]) for k in ("usual", "level", "trail", "thesis")])}
            move = z["held"]["mfe"].to_numpy(float)
            u = b["sd"].to_numpy(float) * h ** .5
            r = {"n": {p: int(per[p].sum()) for p in Z.PAIR}, "plans": {n: {p: {k: v for k, v in x.items() if k in ("n", "filled", "trades", "by_opp", "net", "won", "factor", "stopped", "recovered", "ex", "opp_sure", "ex_sure")} for p, x in Z.made(a, day, h, per).items()} for n, a in z.items()},
                 "caught": {n: {p: round(float(np.nansum(a["net"].to_numpy(float)[per[p]]) / np.nansum(move[per[p]])), 4) for p in Z.PAIR} for n, a in z.items()}, "left": {p: round(float(np.nanmedian(move[per[p]] / u[per[p]])), 3) for p in Z.PAIR},
                 "never_developed": {p: round(float((move[per[p]] < .5 * u[per[p]])[np.isfinite(move[per[p]])].mean()), 4) for p in Z.PAIR}}
            o[name] = r
            if i == 1:                                                                     # the same wave bought only when it ignites
                at = np.full(len(b), -1)
                for k in range(1, h):
                    d = np.minimum(b["t"].to_numpy(int) + k, W.T - 1)
                    hit = (at < 0) & (st[d, b["j"]] == 2) & (b["t"].to_numpy(int) + k < W.T - 1)
                    at[hit] = d[hit]
                g = at >= 0
                x = F.enter(W, np.where(g, at, b["t"]), b["j"].to_numpy(int), side, h, "now")
                x["how"] = np.where(g, x["how"], F.EXPIRED)
                y = F.hold(W, np.where(g, at, b["t"]), b["j"].to_numpy(int), side, h, x, "wide", "time", until=b["t"].to_numpy(int) + h)
                c = F.cost(b["dollars"], b["vol_21"], b["si"], side, y["days"])
                late = np.where(np.isin(y["how"], F.OVER), y["ret"] - c, np.where(x["how"] != F.OPENED, 0.0, np.nan))
                late[b["t"].to_numpy(int) + h >= W.T] = np.nan
                r["ignited"] = round(float(g.mean()), 4)
                r["at_ignition"] = {p: round(float(np.nanmean(late[per[p]])), 5) for p in Z.PAIR}
                r["sooner"] = cut3(Z.better(z["now"]["net"], late, day, h, per))
                pool["ignite"].append((z["now"]["net"].to_numpy(float) - late, day))
            if i in (1, 2, 3):
                pool["tired"].append((z["exit tired"]["net"].to_numpy(float) - z["now"]["net"].to_numpy(float), day))
        res["sides"][w] = o
        say(h, w)
    for k, v in pool.items():
        x, day = np.concatenate([a for a, _ in v]), np.concatenate([d for _, d in v])
        res[k] = cut3({p: Z.sure(x[m], day[m], h) for p, m in periods(day).items()})
    dump(out, f"waves_{h}", res)
    say(h, res["ignite"], res["tired"])


def catalysts(out, _, __, say):
    W, q = World.load(Path(out) / "world"), everybody(out, "e_age", "e_beat", "e_move", "s_63", "sector")
    q = q[(q["e_age"] == 5) & q["e_move"].notna() & q["e_beat"].notna() & (q["e_beat"] != 0)].reset_index(drop=True)
    t, j, c, m = q["t"].to_numpy(int), q["j"].to_numpy(int), W["last"], np.asarray(W["spy_c"])
    day, per, res = q["date"].to_numpy(str), periods(q["date"].to_numpy(str)), {"n": len(q), "sides": {}, "guidance": "no dated record of past guidance: not tested"}
    since, whole = c[t, j] / c[t - 5, j] - m[t] / m[t - 5], c[t, j] / c[t - 6, j] - m[t] / m[t - 6]
    on_day = c[t - 5, j] / c[t - 6, j] - m[t - 5] / m[t - 6]
    usual = np.nanmean(np.stack([W["volume"][t - 5 - k, j] for k in range(1, 51)]), 0)
    hi, lo = np.nanmax(np.stack([W["high"][t - k, j] for k in range(5)]), 0), np.nanmin(np.stack([W["low"][t - k, j] for k in range(5)]), 0)
    quiet = (hi - lo) / lo <= .75 * 1.6 * 5 ** .5 * q["sd"].to_numpy(float)
    heavy = W["volume"][t - 5, j] >= 1.5 * usual
    for side, w in ((1, "buy"), (-1, "short")):
        move, beat = side * on_day > 0, side * q["e_beat"].to_numpy(float) > 0
        kept = side * whole >= .5 * side * on_day
        f = {"move": move, "surprise": beat, "surprise and move agree": move & beat, "move against the surprise": move & ~beat, "agree, ahead since": move & beat & (side * since > 0), "agree, heavy volume": move & beat & heavy, "agree, sector with it": move & beat & (side * q["s_63"].to_numpy(float) > 0), "agree, quiet since": move & beat & quiet,
             "agree, still holds": move & beat & kept, "agree, gave it back": move & beat & ~kept, "all": move & beat & (side * since > 0) & heavy & (side * q["s_63"].to_numpy(float) > 0) & kept}
        o = res["sides"][w] = {}
        for h in (10, 21, 42, 63):
            z, us = Z.table(W, q, h, side, R.HELD), Z.table(W, q, h, side, R.USUAL)
            ex = z["net"].to_numpy(float) - z["avg"].to_numpy(float)
            ret = z["ret"].to_numpy(float) - z["avg"].to_numpy(float)
            o[h] = {k: {p: {"n": int((a := g & per[p]).sum()), "net": Z.cut(Z.sure(z["net"].to_numpy(float)[a], day[a], h)), "ex": Z.cut(Z.sure(ex[a], day[a], h)), "plan": Z.cut(Z.sure(us["net"].to_numpy(float)[a], day[a], h)), "went_on": round(float((ret[a & np.isfinite(ret)] > 0).mean()), 4)} for p in Z.PAIR} for k, g in f.items()}
        say(w, {k: [v[p]["ex"] and round(100 * v[p]["ex"][0], 2) for p in Z.PAIR] for k, v in o[42].items()})
    dump(out, "catalysts", res)


def conditions(out, _, __, say, root=None):
    from barstore.opportunity import store
    q = everybody(out, "r_126", "e_age", *[f"{k}_dir" for k in E.NAMES], "squeeze_move")
    root = Path(out).parents[1] / "opportunity"
    o = pd.concat([store.read(root, outcomes=[f"{c}_{h}" for h in (10, 21, 63) for c in ("ret", "avg", "mkt")], first=y, last=y).sort_values(["date", "sid"], kind="stable") for y in range(2017, 2027)], ignore_index=True)
    if not (o["sid"].to_numpy(str) == q["sid"].to_numpy(str)).all() or not (o["date"].to_numpy(str) == q["date"].to_numpy(str)).all():
        raise SystemExit("tables are not in the same order")
    D, res = Y.Days(q["date"].to_numpy(str)), {}
    g = lambda c: o[c].to_numpy(float)
    line = lambda s, y, ok: D.corr(D.rank(s, ok & np.isfinite(s) & np.isfinite(y)), D.rank(y, ok & np.isfinite(s) & np.isfinite(y)), ok & np.isfinite(s) & np.isfinite(y))
    every = np.ones(len(q), bool)
    size = np.abs(g("mkt_10")) / (q["sd"].to_numpy(float) * 10 ** .5)
    res["12"] = Y.split(line(q["squeeze_move"].to_numpy(float), size, every), 10)
    cat, fresh = q["catalyst_dir"].to_numpy(float), q["e_age"].to_numpy(float) <= 10
    a, b = line(cat, g("avg_10"), fresh), line(cat, g("avg_10"), ~fresh)
    res["13"] = Y.split((a - b).dropna(), 10) | {"parts": {"within 10 sessions of a report": Y.split(a, 10), "otherwise": Y.split(b, 10)}}
    half = D.rank(q["r_126"].to_numpy(float), np.isfinite(q["r_126"].to_numpy(float))) / np.bincount(D.code, minlength=D.n)[D.code]
    a, b = line(q["turn_dir"].to_numpy(float), g("avg_21"), half > 1 / 6), line(q["turn_dir"].to_numpy(float), g("avg_21"), half < -1 / 6)
    res["14"] = Y.split((a - b).dropna(), 21) | {"parts": {"strong over half a year": Y.split(a, 21), "weak over half a year": Y.split(b, 21)}}
    res["15"] = Y.split(line(q["leader_dir"].to_numpy(float), g("avg_63"), every), 63)
    say({k: [round(100 * v[p]["mean"], 2) for p in Z.PAIR] for k, v in res.items()})
    rows = pd.read_parquet(Path(out) / "rows.parquet", columns=["sid", "date", "kind", "side", "h"])
    at = pd.Series(np.arange(len(q)), pd.MultiIndex.from_arrays([q["sid"], q["date"]]))
    res["inside"] = {}
    for kind, eng, h in (("turn", "turn", 21), ("catalyst", "catalyst", 10), ("squeeze", "squeeze", 10), ("momentum", "turn", 63), ("trend", "leader", 21), ("breakout", "squeeze", 10)):
        for side, w in ((1, "buy"), (-1, "short")):
            m = rows[(rows["kind"] == kind) & (rows["side"] == side)].drop_duplicates(["sid", "date"])
            on = np.zeros(len(q), bool)
            on[at.reindex(pd.MultiIndex.from_arrays([m["sid"], m["date"]])).to_numpy()] = True
            res["inside"][f"{kind}|{w}|{eng}|{h}"] = Y.split(line(side * q[f"{eng}_dir"].to_numpy(float), side * g(f"avg_{h}"), on), h)
    dump(out, "conditions", res)
    say("done")


def frame(q, z, side, size="equal"):
    """Trades for the account from a table of study.table()."""
    on = (z["entry"] == F.OPENED).to_numpy() & ~np.isin(z["how"], (F.NEVER,))
    a, b = q[on].reset_index(drop=True), z[on].reset_index(drop=True)
    return pd.DataFrame({"j": a["j"], "side": side, "at": b["at"], "px": b["px"].astype(float), "out": b["out"], "px_out": b["px_out"].astype(float), "at_open": b["at_open"], "half_at": b["half_at"], "half_px": b["half_px"].astype(float), "how": b["how"], "stale": b["stale"], "away": (b["stop0"].astype(float) / b["px"] - 1).abs(), "sd": a["sd"], "vol_21": a["vol_21"],
                         "dollars": a["dollars"], "sector": pd.factorize(a["sector"].fillna("Unknown"), sort=True)[0], "order": a["order"], "fee": X.one_way(a["dollars"], a["vol_21"]), "rate": X.borrow_rate(a["si"], a["dollars"]) if side < 0 else 0.0})


def accounts(out, h, side, say):
    """One account for every plan at equal size, and the plan of phase 6 at four sizes."""
    W = World.load(Path(out) / "world")
    spy, first = pd.Series(np.asarray(W["spy_c"]), W.days).pct_change().fillna(0.0), W.day["2017-01-03"]
    res, curves = {}, {}
    if side:
        q, z, day, per = load(out, h, side)
        jobs = [(n, "equal") for n in z if n not in R.BREAKS] + [(n, s) for n in ("usual plan", "now.wide.time") for s in R.SIZES if s != "equal"]
        made = lambda n, s: P.run(W, frame(q, z[n], side), s, first=first)
    else:
        a, b = load(out, h, 1), load(out, h, -1)
        jobs = [(n, s) for n in ("usual plan", "now.wide.time") for s in R.SIZES]
        code = pd.Index(sorted(set(a[0]["sector"].fillna("Unknown")) | set(b[0]["sector"].fillna("Unknown"))))
        made = lambda n, s: P.run(W, pd.concat([frame(x[0], x[1][n], sd).assign(sector=lambda f: code.get_indexer(x[0]["sector"].fillna("Unknown")[((x[1][n]["entry"] == F.OPENED) & (x[1][n]["how"] != F.NEVER)).to_numpy()])) for x, sd in ((a, 1), (b, -1))], ignore_index=True), s, first=first)
    for n, s in jobs:
        d = made(n, s)
        res[f"{n}|{s}"] = {p: P.measure(d[(d.index >= x) & (d.index <= y)], spy, both=not side) for p, (x, y) in WHOLE.items()}
        curves[f"{n}|{s}"] = d["equity"]
    (Path(out) / "accounts").mkdir(exist_ok=True)
    dump(Path(out) / "accounts", f"{h}_{side}", res)
    pd.DataFrame(curves).to_parquet(Path(out) / f"accounts/{h}_{side}.parquet")
    say(h, side, {k: [round(100 * (v[p] or {}).get("a_year", 0), 1) for p in Z.PAIR] for k, v in res.items() if k.startswith(("usual", "now.wide.time", "now.none"))})


GOALS, STOPS_ = (.5, 1.0, 1.5, 2.0), ("usual", "wide")


def ranges(out, h, side, say):
    q, z, day, per = load(out, h, side)
    W, t, j = World.load(Path(out) / "world"), q["t"].to_numpy(int), q["j"].to_numpy(int)
    year, held = np.array([int(d[:4]) for d in day]), z["now.none.time"]
    u = q["sd"].to_numpy(float) * h ** .5
    x = F.enter(W, t, j, side, h, "now")
    ok = np.isin(held["how"], F.OVER)
    hit, when = {}, {}
    for s in STOPS_:
        for g in GOALS:
            y = F.hold(W, t, j, side, h, x, s, "time", target=g)
            hit[f"{g}|{s}"] = np.where(np.isin(y["how"], F.OVER), y["how"] == F.TARGET, np.nan)
            when[f"{g}|{s}"] = np.where(y["how"] == F.TARGET, y["days"], np.nan)
    third = np.floor(q.groupby("date")["vol_21"].rank(pct=True).clip(upper=.999) * 3).fillna(1).astype(int).to_numpy()
    kind = q["kind"].to_numpy(str)
    up, dn = held["mfe"].to_numpy(float) / u, held["mae"].to_numpy(float) / u
    res = {"h": h, "side": side, "cells": {}, "forecast": {}}
    first = {y: t[year == y].min() for y in np.unique(year)}
    for k, v in hit.items():                                                                # year by year, from what was over before the year
        said, plain = np.full(len(v), np.nan), np.full(len(v), np.nan)
        for y in sorted(first)[1:]:
            old, now = (t + h < first[y]) & np.isfinite(v), year == y
            if old.sum() < 300:
                continue
            plain[now] = v[old].mean()
            for c in np.unique(kind):
                a, b = old & (kind == c), now & (kind == c)
                if a.sum() < 100:
                    continue
                said[b] = v[a].mean()
                for i in range(3):
                    if (a & (third == i)).sum() >= 300:
                        said[b & (third == i)] = v[a & (third == i)].mean()
        m = np.isfinite(said) & np.isfinite(v)
        e, e0 = (said[m] - v[m]) ** 2, (plain[m] - v[m]) ** 2
        ten = np.minimum((pd.Series(said[m]).rank(pct=True, method="first") * 10).astype(int), 9).to_numpy()
        tenths = [[round(float(said[m][ten == i].mean()), 4), round(float(v[m][ten == i].mean()), 4)] for i in range(10)]
        miss = float(np.mean([abs(a - b) for a, b in tenths]))
        g = Z.sure(e0 - e, day[m], h)
        res["forecast"][k] = {"n": int(m.sum()), "skill": round(float(1 - e.mean() / e0.mean()), 4), "gain": Z.cut(g), "miss": round(miss, 4), "tenths": tenths, "usable": bool(g and g["low"] > 0 and miss <= .03)}
    qs = lambda v: [round(float(x), 3) for x in np.nanquantile(v, (.1, .25, .5, .75, .9))]
    for c in np.unique(kind):
        for i in (None, 0, 1, 2):
            m = (kind == c) & ok & (True if i is None else third == i)
            if m.sum() >= (100 if i is None else 300):
                res["cells"][f"{c}|{'all' if i is None else i}"] = {"n": int(m.sum()), "for": qs(up[m]), "against": qs(dn[m]), "end": qs(held["ret"].to_numpy(float)[m] / u[m]), "chance": {k: round(float(np.nanmean(v[m])), 4) for k, v in hit.items()}, "days": {k: None if not np.isfinite(v[m]).any() else round(float(np.nanmedian(v[m])), 1) for k, v in when.items()}}
    (Path(out) / "ranges").mkdir(exist_ok=True)
    dump(Path(out) / "ranges", f"{h}_{side}", res)
    say(h, side, {k: (v["skill"], v["miss"], v["usable"]) for k, v in res["forecast"].items()})


def momentum(out, _, __, say):
    """Hypothesis A with the account of the Daily Book."""
    from barstore.book import account as A
    W, q = World.load(Path(out) / "world"), everybody(out, "sector", "beta", "momentum", "residual", "cap", "r_126", "m_spy_200")
    names = np.array(W.names)
    src, root = Path(out).parents[1] / "testset", Path(out).parents[1] / "opportunity"
    p = pd.DataFrame({"ticker": names[q["j"]], "date": q["date"], "beta": q["beta"], "sector": "all", "group": q["sector"].astype(str), "score": q["momentum"]})
    short = pd.DataFrame({"date": ["2016-01-04"], "ticker": [names[0]], "share": [.01]})                          # buys only: borrowing plays no part
    M = A.load(str(src), p, short)
    say("prices", M.close.shape)
    days, cols = pd.Index(M.days), pd.Index(M.names[:-1])
    t, j = days.get_indexer(p["date"]), cols.get_indexer(p["ticker"])
    good = (t >= 0) & (j >= 0)

    def wide(v):
        m = np.full(M.score.shape, np.nan, "float32")
        m[t[good], j[good]] = np.asarray(v, "float32")[good]
        return m
    spy = pd.Series(M.close[:, -1], days).pct_change().fillna(0.0)
    # factors from our own stocks: known at the close before
    r = M.close[1:, :-1] / M.close[:-1, :-1] - 1
    r = np.where(np.abs(r) < 1.5, r, np.nan)

    def spread(c):
        x = pd.DataFrame(wide(q[c])).rank(axis=1, pct=True).to_numpy()[:-1]
        with np.errstate(all="ignore"):
            return pd.Series(np.nanmean(np.where(x > 2 / 3, r, np.nan), 1) - np.nanmean(np.where(x <= 1 / 3, r, np.nan), 1), days[1:]).fillna(0.0)
    X_ = pd.DataFrame({"market": spy[days[1:]], "small minus large": -spread("cap"), "strong minus weak": spread("r_126"), "jumpy minus calm": spread("vol_21")})
    say("factors")
    nobody, L = np.full(M.score.shape, np.nan, "float32"), A.Limits()
    V_ = lambda h, n=50, **k: A.Version("m", parts=h, both=False, names=n, distinct=True, exact=True, limits=L, **k)
    bull = q["m_spy_200"].to_numpy(float) > 0
    base = q["momentum"].to_numpy(float)
    jobs = {**{f"{h} sessions, 50 names": (M, V_(h)) for h in (21, 42, 63)}, "63, 20 names": (M, V_(63, 20)), "63, 100 names": (M, V_(63, 100)), "63, by swings": (M, V_(63, swings=True)), "63, strong beyond its industry": (A.replace(M, score=wide(np.where(q["residual"] > 0, base, np.nan))), V_(63)),
            "63, only above the 200-day average": (A.replace(M, score=wide(np.where(bull, base, np.nan)), down=nobody), V_(63)), "63, sectors in proportion": (M, V_(63, spread=True)), "63, no limits": (M, A.Version("m", parts=63, both=False, names=50, exact=True, distinct=True)),
            "63, as the forward account (one a day, 63 names)": (M, A.Version("m", parts=63, both=False, names=50, least=1, distinct=True, limits=L)),
            "63, 100 names drawn at random": (A.replace(M, score=wide(np.random.default_rng(1).random(len(q)))), V_(63, 100))}
    global _job

    def _job(n):
        d = A.run(*jobs[n])
        return n, d[["equity", "long", "largest", "sector", "longs", "fees", "traded", "over", "breach"]]
    with mp.get_context("fork").Pool(5) as pool:
        got = dict(pool.imap_unordered(_call, list(jobs)))
    say("accounts")
    res, curve = {"accounts": {}}, {}
    for n in jobs:
        d, o = got[n], {}
        for k, (a, b) in WHOLE.items():
            e = d[(d.index >= a) & (d.index <= b)]
            x = e["equity"].pct_change().dropna()
            f = X_.reindex(x.index).fillna(0.0)
            fit = lambda c: np.linalg.lstsq(np.column_stack([np.ones(len(x)), f[c]]), x, rcond=None)[0]
            one, four = fit(["market"]), fit(list(f))
            left = lambda w, c: Z.cut(Y.sure(x - f[c].to_numpy() @ w[1:], x.index.to_numpy(str), 21, 7))
            was = (e["long"] / e["equity"]).shift(1).reindex(x.index)
            yrs, eq = len(x) / 252, e["equity"] / e["equity"].iloc[0]
            g = lambda v: round(float((1 + v).prod() ** (1 / yrs) - 1), 4)
            up = spy.rolling(200).mean().reindex(x.index)
            bull_ = pd.Series(M.close[:, -1], days)
            bull_ = (bull_ > bull_.rolling(200, min_periods=100).mean()).shift(1).reindex(x.index).fillna(True).to_numpy(bool)
            o[k] = {"a_year": g(x), "spy": g(f["market"]), "same_exposure": g(f["market"] * was), "swing": round(float(x.std() * 252 ** .5), 4), "sharpe": round(float(x.mean() / x.std() * 252 ** .5), 3), "sortino": round(float(x.mean() / np.sqrt((np.minimum(x, 0) ** 2).mean()) * 252 ** .5), 3), "spy_sharpe": round(float(f["market"].mean() / f["market"].std() * 252 ** .5), 3),
                    "fall": round(float((eq / eq.cummax() - 1).min()), 4), "spy_fall": round(float(((c := (1 + f["market"]).cumprod()) / c.cummax() - 1).min()), 4), "exposure": round(float(was.mean()), 3), "beta": round(float(one[1]), 3), "alpha": [round(v * 252, 4) if i < 3 else v for i, v in enumerate(left(one, ["market"]))],
                    "alpha_all": [round(v * 252, 4) if i < 3 else v for i, v in enumerate(left(four, list(f)))], "loads": {c: round(float(v), 3) for c, v in zip(f, four[1:])}, "bull": round(float(x[bull_].mean() * 252), 4), "bear": round(float(x[~bull_].mean() * 252), 4) if (~bull_).any() else None, "bear_days": round(float((~bull_).mean()), 3),
                    "spy_bull": round(float(f["market"][bull_].mean() * 252), 4), "spy_bear": round(float(f["market"][~bull_].mean() * 252), 4), "largest": round(float(e["largest"].max()), 4), "sector": round(float(e["sector"].max()), 4), "fees": round(float((e["fees"] / e["equity"]).sum() / yrs), 4), "names": round(float(e["longs"].mean()), 1), "breach_days": round(float((e["over"] > 1 + 1e-9).mean()), 4)}
        res["accounts"][n], curve[n] = o, d["equity"]
        say(n, [(o[p]["names"], o[p]["a_year"], o[p]["sharpe"], o[p]["fall"], o[p]["alpha"][:3], o[p]["alpha_all"][:3]) for p in Z.PAIR])
    c = pd.DataFrame(curve)
    same = [(a, b) for i, a in enumerate(c) for b in list(c)[:i] if np.allclose(c[a], c[b], equal_nan=True)]
    if same:
        raise SystemExit(f"accounts that should differ are the same: {same}")
    c.to_parquet(Path(out) / "momentum_curves.parquet")
    a, b = c["63, by swings"].pct_change().dropna(), c["63 sessions, 50 names"].pct_change().dropna()
    res["16"] = {}
    for k, (x, y) in WHOLE.items():
        m = (a.index >= x) & (a.index <= y)
        res["16"][k] = Z.cut(Y.sure(a[m] / a[m].std() * .01 - b[m] / b[m].std() * .01, a.index[m].to_numpy(str), 21, 7))
    # the picks against stocks like them
    D = Y.Days(q["date"].to_numpy(str))
    pick = D.best(base, np.isfinite(base), 50)
    res["matched"] = {}
    day, costs = q["date"].to_numpy(str), 2 * X.one_way(q["dollars"].to_numpy(float), q["vol_21"].to_numpy(float))

    def _job(h):
        v = alike(W, q, D, pick, h)[0] - costs
        return h, cut3({p: Z.sure(v[pick & D.row[p]], day[pick & D.row[p]], h) for p in Z.PAIR}) | {"known": round(float(np.isfinite(v[pick]).mean()), 3)}
    with mp.get_context("fork").Pool(3) as pool:
        res["matched"] = dict(pool.imap(_call, (21, 42, 63)))
    say("matched", res["matched"])
    dump(out, "momentum", res)


def _call(n):
    return _job(n)


def alike(W, q, D, pick, h, z=None):
    """Return of each row held to the end minus that of at least five others of its day, sector and thirds of swings and beta that were not picked."""
    z = (Z.table(W, q, h, 1, R.HELD) if z is None else z)["ret"].to_numpy(float)
    third = lambda c: np.nan_to_num(np.floor((D.rank(q[c].to_numpy(float), np.isfinite(q[c].to_numpy(float))) / np.bincount(D.code, minlength=D.n)[D.code] + .5) * 2.999), nan=1).astype(int)
    key = ((D.code.astype("int64") * 50 + pd.factorize(q["sector"].fillna("Unknown"))[0]) * 9) + third("vol_21") * 3 + third("beta")
    _, g = np.unique(key, return_inverse=True)
    m = ~pick & np.isfinite(z)
    n, s = np.bincount(g, m, minlength=g.max() + 1), np.bincount(g, np.where(m, z, 0), minlength=g.max() + 1)
    with np.errstate(all="ignore"):
        return np.where(n[g] >= 5, z - s[g] / n[g], np.nan), n[g]
