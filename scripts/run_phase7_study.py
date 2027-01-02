"""The parts of run_phase7.py that work on the kept opportunities."""
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.trade import rules as R, study as Z
from barstore.trade.world import World


def opps(out, h=None, side=None):
    q = pd.read_parquet(Path(out) / "opps.parquet")
    q = q[q["kind"].ne("watch")]                                                       # nothing has happened yet: there is no trade
    if h:
        q = q[(q["h"] == h) & (q["side"] == side)]
    return q.reset_index(drop=True)


def trades(out, h, side, say):
    W, q = World.load(Path(out) / "world"), opps(out, h, side)
    (Path(out) / "trades").mkdir(exist_ok=True)
    got = {n: Z.table(W, q, h, side, p) for n, p in R.trials().items()}
    for n, p in R.BREAK_TRIALS.items():
        if (q["kind"] == "breakout").any():
            got[n] = Z.table(W, q, h, side, p).where(q["kind"].eq("breakout"))
    pd.concat(got, axis=1).pipe(lambda d: d.set_axis([f"{a}|{b}" for a, b in d.columns], axis=1)).to_parquet(Path(out) / f"trades/{h}_{side}.parquet", index=False)
    say(h, side, len(q), {n: round(float(100 * z["net"].mean()), 2) for n, z in got.items()})


def load(out, h, side):
    q, d = opps(out, h, side), pd.read_parquet(Path(out) / f"trades/{h}_{side}.parquet")
    names = list(dict.fromkeys(c.split("|")[0] for c in d))
    z = {n: d[[c for c in d if c.split("|")[0] == n]].set_axis([c.split("|")[1] for c in d if c.split("|")[0] == n], axis=1) for n in names}
    day = q["date"].to_numpy(str)
    return q, z, day, {"early": day <= "2020-12-31", "late": day >= "2021-01-01"}


def slices(q):
    """The groups the lab can look at, known at the signal."""
    day = q.groupby("date")
    third = lambda c: np.floor(day[c].rank(pct=True).clip(upper=.999) * 3).fillna(1).astype(int).to_numpy()
    from barstore.alpha import board as B
    bull = q["m_spy_200"].to_numpy(float) > 0
    wild = q["m_vol"].to_numpy(float) > .01
    return {"market": (np.where(bull, np.where(wild, 1, 0), np.where(wild, 3, 2)), ["rising, calm", "rising, wild", "falling, calm", "falling, wild"]), "swings": (third("vol_21"), ["calm stocks", "middle", "jumpy stocks"]), "dollars": (third("dollars"), ["less traded", "middle", "most traded"]),
            "state": (q["state"].to_numpy(int), list(B.STATES)), "sector": pd.factorize(q["sector"].fillna("Unknown"), sort=True)}


def judge(out, h, side, say):
    q, z, day, period = load(out, h, side)
    t, year = q["t"].to_numpy(int), np.array([int(d[:4]) for d in day])
    main, r = [n for n in z if n not in R.BREAKS], {"h": h, "side": side, "n": len(q)}
    net = {n: z[n]["net"].to_numpy(float) for n in z}
    r["plans"] = {n: Z.made(z[n], day, h, period) for n in main}
    say(h, side, "plans")
    usual, b = "usual plan", {}
    for n in main:
        if n != usual:
            b[n] = {"usual plan": Z.better(net[n], net[usual], day, h, period)}
    base = {"stop": "now.usual.time", "exit": "now.wide.time", "entry": "now.wide.time"}
    family = {"stop": [f"now.{k}.time" for k in R.STOPS if k != "usual"], "exit": [f"now.wide.{k}" for k in R.EXITS if k != "time"], "entry": [f"{k}.wide.time" for k in R.ENTRIES if k != "now"]}
    for f, names in family.items():
        for n in names:
            b[n][f] = Z.better(net[n], net[base[f]], day, h, period)
        for n, c in zip(names, Z.corrected([b[n][f] for n in names])):
            b[n][f]["chance"] = c
    whole = [n for n in b if ".none." not in n]
    for n, c in zip(whole, Z.corrected([b[n]["usual plan"] for n in whole])):
        b[n]["usual plan"] |= {"chance": c, "better": Z.holds(b[n]["usual plan"], c)}
    wins = [n for n in whole if b[n]["usual plan"]["better"]]
    r["better"], r["use"] = {n: {k: {p: (Z.cut(v[p]) if p in Z.PAIR else v[p]) for p in v} for k, v in x.items()} for n, x in b.items()}, max(wins, key=lambda n: min(b[n]["usual plan"][p]["mean"] for p in Z.PAIR)) if wins else usual
    say(h, side, "better", r["use"])
    r["waiting"] = {k: {p: Z.waiting(z["now.wide.time"], z[f"{k}.wide.time"], period[p]) for p in Z.PAIR} for k in R.ENTRIES if k != "now"}
    r["ways_out"] = {n: {p: Z.ways_out(z[n], period[p]) for p in Z.PAIR} for n in main if n not in [f"{k}.wide.time" for k in R.ENTRIES]}
    y = Z.year_by_year({n: net[n] for n in main if ".none." not in n}, t, t + h, year, h)
    r["year_by_year"] = {"chosen": y["chosen"], "net": Z.cut(Z.sure(y["net"], day, h)), "usual": Z.cut(Z.sure(np.where(np.isfinite(y["net"]), net[usual], np.nan), day, h)), "gain": Z.cut(Z.sure(y["net"] - net[usual], day, h))}
    # every category by itself, and the groups of the lab
    code = lambda v, m: [int(m.sum()), *[None if not np.isfinite(x) else round(float(x), 5) for x in v]]

    def few(n, m):
        a, e, hw = net[n][m], z[n]["entry"].to_numpy()[m], z[n]["how"].to_numpy()[m]
        over = np.isin(hw, Z.F.OVER)
        x = a[over]
        if len(a) < 50 or not len(x):
            return [len(a)]
        ex = x - z[n]["avg"].to_numpy(float)[m][over]
        return [len(a), *[round(float(v), 5) for v in (np.nanmean(a), (e == Z.F.OPENED).mean(), x.mean(), (x > 0).mean(), x[x > 0].sum() / max(-x[x <= 0].sum(), 1e-9), np.nanmean(ex), x[x > 0].mean() if (x > 0).any() else 0, x[x <= 0].mean() if (x <= 0).any() else 0)]]
    r["kinds"] = {k: {n: {p: few(n, (q["kind"] == k).to_numpy() & period[p]) for p in Z.PAIR} for n in (z if k == "breakout" else main)} for k in sorted(q["kind"].unique())}
    r["slices"] = {g: {names[i]: {n: {p: few(n, (c == i) & period[p]) for p in Z.PAIR} for n in main} for i in range(len(names)) if (c == i).sum() >= 200} for g, (c, names) in slices(q).items()}
    r["evidence"] = {f"{k}|{h}|{n}": Z.made(z[n], day, h, period, (q["kind"] == k).to_numpy()) for k in sorted(q["kind"].unique()) for n in {usual, r["use"], "now.none.time"}}
    (Path(out) / "judge").mkdir(exist_ok=True)
    (Path(out) / f"judge/{h}_{side}.json").write_text(__import__("json").dumps(r, allow_nan=False, default=float))
    say(h, side, "done", r["year_by_year"])


def rough(x, day, cells, size):
    """Mean by cell with a rough 95% range that lets trades of one month move together. (n, mean, half width)."""
    ok = np.isfinite(x)
    x, c, m = x[ok], cells[ok], pd.factorize(pd.Series(day[ok]).str[:7])[0]
    n = np.bincount(c, minlength=size)
    with np.errstate(all="ignore"):
        mean = np.bincount(c, x, minlength=size) / n
        k = int(m.max()) + 1 if len(m) else 1
        s = np.bincount(c * k + m, x - mean[c], minlength=size * k).reshape(size, k)
        return n, mean, 1.96 * np.sqrt((s ** 2).sum(1)) / n


CUBE = ("n", "by_opp", "by_opp_pm", "trades", "net", "net_pm", "won", "gain", "loss", "factor", "ex", "ex_spy", "cost", "days", "stopped", "expired", "unresolved")


def cube(out, h, side, say):
    """Every plan in every group of the lab, for every category: OUT/cube/H_SIDE.json. One list a cell, in the order of CUBE; missing under 50 cases."""
    import json
    q, z, day, period = load(out, h, side)
    F = Z.F
    groups = {"all": (np.zeros(len(q), int), ["all"]), **slices(q)}
    res = {"fields": CUBE, "plans": [n for n in z if n not in R.BREAKS], "groups": {g: list(map(str, names)) for g, (_, names) in groups.items()}, "cells": {}}
    for kind in ["all", *sorted(q["kind"].unique())]:
        mk = np.ones(len(q), bool) if kind == "all" else (q["kind"] == kind).to_numpy()
        for p in Z.PAIR:
            m = mk & period[p]
            if m.sum() < 50:
                continue
            for g, (code, names) in groups.items():
                if kind != "all" and len(q["kind"].unique()) == 1:
                    continue
                c, k = np.maximum(np.asarray(code)[m], 0), len(names)
                for n in res["plans"]:
                    a = z[n][m]
                    net, e, how = a["net"].to_numpy(float), a["entry"].to_numpy(), a["how"].to_numpy()
                    over = np.isin(how, F.OVER)
                    cnt, opp, opp_pm = rough(net, day[m], c, k)
                    tr, mean, pm = rough(np.where(over, net, np.nan), day[m], c, k)
                    add = lambda v, w=over: np.bincount(c[w], np.nan_to_num(np.broadcast_to(np.asarray(v, float), len(c))[w]), minlength=k)
                    with np.errstate(all="ignore"):
                        up, dn = add(net, over & (net > 0)), add(net, over & (net <= 0))
                        nu, nd = add(1, over & (net > 0)), add(1, over & (net <= 0))
                        cols = np.column_stack([np.bincount(c, minlength=k), opp, opp_pm, tr, mean, pm, nu / tr, up / nu, dn / nd, up / -dn, mean - add(a["avg"]) / tr, mean - add(a["spy"]) / tr, add(a["cost"]) / tr, add(a["days"]) / tr, add(how == F.STOP) / tr,
                                                np.bincount(c[~np.isin(e, (F.OPENED, F.WAITING))], minlength=k), np.bincount(c[np.isin(how, (F.UNRESOLVED, F.DOUBT, F.HALTED))], minlength=k)])
                    for i, name in enumerate(names):
                        if tr[i] >= 50:
                            res["cells"][f"{kind}|{g}|{name}|{n}|{p}"] = [int(v) if j in (0, 3, 15, 16) else None if not np.isfinite(v) else float(f"{v:.3g}") for j, v in enumerate(cols[i])]
    (Path(out) / "cube").mkdir(exist_ok=True)
    f = Path(out) / f"cube/{h}_{side}.json"
    f.write_text(json.dumps(res, allow_nan=False, separators=(",", ":")))
    say(h, side, len(res["cells"]), f"{f.stat().st_size / 1e6:.2f} MB")


def readiness(out, h, side, say):
    """Exploratory: what opportunities made by their first readiness, and what was left after five sessions by how they had changed."""
    import json
    from barstore.trade import follow as F, readiness as G
    W = World.load(Path(out) / "world")
    q, z, day, period = load(out, h, side)
    t, j = q["t"].to_numpy(int), q["j"].to_numpy(int)
    a = G.look(W, t, t, j, side, h)
    res = {"state": {}, "change": {}, "state_after": {}}
    net, held, res["n"] = z["usual plan"]["net"].to_numpy(float), z["now.none.time"]["net"].to_numpy(float), len(q)
    f = lambda x, m: {p: Z.cut(Z.sure(x[m & period[p]], day[m & period[p]], h)) for p in Z.PAIR} | {"n": {p: int((m & period[p]).sum()) for p in Z.PAIR}}
    for i, s in enumerate(G.STATES):
        m = a["state"] == i
        if m.sum() >= 200:
            res["state"][s] = {"plan": f(net, m), "held": f(held, m)}
    if h > 5:                                                                              # bought now or kept: from the next open to the same end
        k = t + 5 < W.T
        b = G.look(W, t[k], t[k] + 5, j[k], side, h)
        x = F.enter(W, t[k] + 5, j[k], side, h, "now")
        y = F.hold(W, t[k] + 5, j[k], side, h, x, "none", "time", until=t[k] + h)
        left = np.full(len(q), np.nan)
        left[k] = np.where(np.isin(y["how"], F.OVER), y["ret"], np.nan)
        for key, names in (("change", G.CHANGES), ("state", G.STATES)):
            full = np.full(len(q), -1)
            full[k] = b[key]
            for i, s in enumerate(names):
                m = full == i
                if m.sum() >= 200:
                    res["change" if key == "change" else "state_after"][s] = f(left, m)
    (Path(out) / "readiness").mkdir(exist_ok=True)
    (Path(out) / f"readiness/{h}_{side}.json").write_text(json.dumps(res, allow_nan=False))
    say(h, side, {k: [v[p] and round(100 * v[p][0], 2) for p in Z.PAIR] for k, v in res["change"].items()})


def effects(out, _, __, say):
    """Part 1 in numbers: what each correction changes in the earlier results."""
    import json
    from barstore.trade import follow as F
    W, r, res = World.load(Path(out) / "world"), pd.read_parquet(Path(out) / "rows.parquet", columns=["t", "j", "side", "kind", "h", "open", "fits", "near", "hard", "soon", "dollars", "vol_21", "si", "date"]), {}
    r = r[r["fits"] & r["kind"].ne("watch")].reset_index(drop=True)
    net, how, late = np.full(len(r), np.nan), np.zeros(len(r), "int8"), np.zeros(len(r), bool)
    for (h, s), g in r.groupby(["h", "side"]):
        i = g.index.to_numpy()
        x, y = F.trade(W, g["t"].to_numpy(), g["j"].to_numpy(), int(s), int(h), R.USUAL)
        net[i] = np.where(np.isin(y["how"], F.OVER), y["ret"] - F.cost(g["dollars"].to_numpy(float), g["vol_21"].to_numpy(float), g["si"].to_numpy(float), int(s), y["days"]), np.nan)
        how[i], late[i] = y["how"], y["late"]
    r["net"], r["early"] = net, r["date"] <= "2020-12-31"
    say("stock-days", len(r))
    f = lambda m: [[int(np.isfinite(net[m & w]).sum()), round(float(np.nanmean(net[m & w])), 5)] for w in (r["early"].to_numpy(), ~r["early"].to_numpy())]
    every, soon, door = np.ones(len(r), bool), r["soon"].to_numpy(bool), r["open"].to_numpy(bool)
    res["reports"] = {"left_out_before": int(soon.sum()), "share": round(float(soon.mean()), 4), "before": f(~soon), "after": f(every), "only_those": f(soon), "by_kind": {}}
    for (k, s, h), g in r.groupby(["kind", "side", "h"]):
        m = np.zeros(len(r), bool)
        m[g.index] = True
        res["reports"]["by_kind"][f"{k}|{'buy' if s > 0 else 'short'}|{h}"] = {"before": f(m & ~soon), "after": f(m)}
    sign = lambda v: all(x[1] > 0 for x in v)
    res["reports"]["turned"] = [k for k, v in res["reports"]["by_kind"].items() if sign(v["before"]) != sign(v["after"])]
    res["door"] = {"fits": len(r), "open": int(door.sum()), "not_near": int((~r["near"]).sum()), "hard": int(r["hard"].sum()), "after": f(door)}
    res["halts"] = {"trades": int(np.isfinite(net).sum()), "sold_late": int(late.sum()), "sold_late_net": round(float(np.nanmean(net[late])), 5) if late.any() else None, **{n: int((how == c).sum()) for n, c in (("halted", F.HALTED), ("unresolved", F.UNRESOLVED), ("doubt", F.DOUBT), ("left", F.ENDED))}}
    o = pd.read_parquet(Path(out) / "opps.parquet", columns=["kind"])
    res["once"] = {"stock_days": int(door.sum()), "opportunities": int(o["kind"].ne("watch").sum())}
    old = {(x["score"], x["side"], x["limits"]): x for g in ("accounts51.json",) for x in json.loads((Path(out).parent / "phase6" / g).read_text())}
    old |= {(x["score"], x["side"], x["limits"]): x for x in json.loads((Path(out).parent / "phase6/accounts51_waves.json").read_text())}
    res["net"] = []
    for g in ("waves", "ridge"):
        for x in json.loads((Path(out) / f"accounts51_{g}.json").read_text()):
            k = (x["score"], x["side"], x["limits"])
            if k in old:
                res["net"].append({"score": x["score"], "side": x["side"], "limits": x["limits"], "before": [old[k][p].get("a_year") for p in Z.PAIR], "after": [x[p].get("a_year") for p in Z.PAIR], "most_net": [x[p].get("most_net") for p in Z.PAIR], "breach_days": [x[p].get("breach_days") for p in Z.PAIR], "relief_days": [x[p].get("relief_days") for p in Z.PAIR]})
    (Path(out) / "effects.json").write_text(json.dumps(res, allow_nan=False))
    say(json.dumps({k: v if k != "reports" else {a: b for a, b in v.items() if a != "by_kind"} for k, v in res.items() if k != "net"}))
    for x in res["net"]:
        print(x)
