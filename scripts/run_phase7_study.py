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
