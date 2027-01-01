"""The research behind answers.py: do the six answers hold, are waves found in time, what sets winners apart, what follows each stage. Rules: docs/research/2027-01-01-phase-4-rules.md, part A.
Learned on 2014 to 2020, read on 2021 to 2026. Those later years were looked at before, so they can contradict a finding but not prove it."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from barstore.intel import answers as A, lifecycle as W, setups as S
from barstore.lab import engine as E, evidence as V
from barstore.opportunity import features as F, store, waves as P

SPLIT, STEP = "2021-01-01", 5
CAT = {21: "short", 63: "medium", 126: "long"}


def sure(x: pd.Series, day: pd.Series, hold: int) -> dict | None:
    b = V.bootstrap(pd.Series(x).reset_index(drop=True), pd.Series(day).reset_index(drop=True), hold) if len(x) else None
    return None if b is None else {k: round(float(b[k]), 5) for k in ("mean", "low", "high", "p")}


def rows(root, out, features=(), outcomes=(), life=(), targets=(), step: int = STEP, first: int = 0) -> pd.DataFrame:
    """Stock-days of the database with what is asked for from its tables, joined on security and day."""
    days = np.sort(np.concatenate([pd.read_parquet(f"{root}/features/{y}.parquet", columns=["date"])["date"].unique() for y in store.years(root)]))
    keep, parts = set(days[first::step]), []
    for y in store.years(root):
        z = store.read(root, features=list(features), outcomes=list(outcomes), first=y, last=y)
        for name, cols in ((f"{root}/lifecycle/{y}.parquet", life), (f"{out}/targets/{y}.parquet", targets)):
            if cols:
                z = z.merge(pd.read_parquet(name, columns=["sid", "date", *cols]), on=["sid", "date"], how="left", validate="one_to_one")
        z = z[z["date"].isin(keep)] if step > 1 else z
        parts.append(z.astype({c: "float32" for c in z.columns if z[c].dtype == "float64"} | {"ticker": "category", "sector": "category", "industry": "category"}))
    z = pd.concat(parts, ignore_index=True)
    return z.drop(columns=["sector", "industry"])


def one_horizon(root, out, h: int, say=print) -> dict:
    """All six questions for one holding time."""
    need = [f"{k}_{h}" for k in ("up", "dn", "size", "when", "dip", "pop")]
    z = rows(root, out, list(dict.fromkeys([*A.P.USED, "dollars", "r_126", "r_5"])), [f"{k}_{h}" for k in ("ret", "avg", "mfe", "mae", "state")], A.EXTRA, need)
    z[f"ok_{h}"] = store.usable(z[f"state_{h}"])
    day, X = z["date"].to_numpy(str), A.design(z)
    days = np.sort(np.unique(day))
    old, new = np.isin(day, days[days < SPLIT][:-(h // STEP + 2)]), day >= SPLIT
    r, score = {"weights": {}, "check": {}, "rows": [int(old.sum()), int(new.sum())]}, {}
    for q, (_, (rival, sign)) in A.QUESTIONS.items():
        y, yes = A.target(z, q, h)
        w = P.learn(X[old], y[old], day[old])
        score[q] = X @ w
        plain = sign * z.groupby("date")[rival].rank(pct=True).to_numpy()
        res = {}
        for name, m in (("learn", old), ("check", new)):
            a, b = P.order(score[q][m], yes[m], day[m]), P.order(plain[m], yes[m], day[m])
            res[name] = {"order": P.sure(a, h), "rival": P.sure(b, h), "gain": P.sure((a - b).dropna(), h, 0.0), "days": len(a)}
        g = res["check"]["gain"]
        res["beats"] = bool(g and g["low"] > 0 and res["check"]["order"]["low"] > .5)
        res["why"] = [{"feature": A.USED[i], "weight": round(float(w[i]), 4)} for i in np.argsort(-np.abs(w))[:6]]
        r["weights"][q], r["check"][q] = [round(float(v), 6) for v in w], res
    ok = z[f"ok_{h}"].to_numpy(bool)
    up, dn = z[f"up_{h}"].to_numpy(float), z[f"dn_{h}"].to_numpy(float)
    ten = {q: A.tenths(score[q], day) for q in score}
    five = A.tenths(score["direction"], day, 5)
    grid = lambda y, m: [[round(float(np.nanmean(y[m & ok & (ten["potential"] == a) & (five == b)])), 4) for b in range(1, 6)] for a in range(1, 11)]
    for name, m in (("", old), ("_check", new)):
        r[f"grid_up{name}"], r[f"grid_dn{name}"] = grid(up, m), grid(dn, m)
        r[f"base_up{name}"], r[f"base_dn{name}"] = round(float(np.nanmean(up[m & ok])), 4), round(float(np.nanmean(dn[m & ok])), 4)
        mid = lambda col, q: [[round(float(v), 4) for v in np.nanquantile(z[col].to_numpy(float)[m & ok & (ten[q] == d)], [.25, .5, .75])] for d in range(1, 11)]
        r[f"magnitude{name}"], r[f"duration{name}"], r[f"fall{name}"], r[f"rise{name}"] = mid(f"size_{h}", "magnitude"), mid(f"when_{h}", "duration"), mid(f"mae_{h}", "fall"), mid(f"mfe_{h}", "rise")
        for k in ("dip", "pop"):
            r[f"{k}{name}"] = [round(float(np.nanmean(z[f"{k}_{h}"].to_numpy(float)[m & ok & (ten[k] == d)])), 4) for d in range(1, 11)]
    r["lists"] = {}
    top = pd.Series(score["potential"]).groupby(day).rank(pct=True).to_numpy() > .8
    lean = pd.Series(np.where(top, score["direction"], np.nan)).groupby(day).rank(pct=True).to_numpy()
    for side, s, pick in (("buy", 1, lean > .9), ("short", -1, lean <= .1)):
        cost = 2 * E.costs(z["dollars"].to_numpy()) + (E.BORROW * h / 252 if s < 0 else 0)
        net, ex = s * z[f"ret_{h}"] - cost, s * z[f"avg_{h}"] - cost
        r["lists"][side] = {n: {"net": sure(net[pick & m & ok], z["date"][pick & m & ok], h), "ex": sure(ex[pick & m & ok], z["date"][pick & m & ok], h), "rows": int((pick & m & ok).sum())} for n, m in (("learn", old), ("check", new))}
    say(h, {q: (r["check"][q]["check"]["order"] or {}).get("mean") for q in A.QUESTIONS})
    return r


def analogues(root, out, say=print) -> dict:
    """The 200 most similar earlier cases of the learning years for random stock-days of the check years (and, leaving out its own year, of the learning years): do they order what follows, and do their ranges hold?"""
    hs = (21, 63, 126)
    z = rows(root, out, [*dict.fromkeys([*[a for a in A.ALIKE if not a.endswith("size")], "dollars"])], [f"{k}_{h}" for h in hs for k in ("ret", "avg", "state")], [a for a in A.ALIKE if a.endswith("size")], [f"{k}_{h}" for h in hs for k in ("up", "dn")])
    X, day = A.alike(z), z["date"].to_numpy(str)
    for h in hs:
        bad = ~store.usable(z[f"state_{h}"])
        for k in ("ret", "avg", "up", "dn"):
            z.loc[bad, f"{k}_{h}"] = np.nan
    days = np.sort(np.unique(day))
    lib = np.isin(day, days[days < SPLIT][:-(126 // STEP + 2)]) & z[[f"ret_{h}" for h in hs]].notna().all(axis=1).to_numpy()
    L, block = np.flatnonzero(lib), pd.factorize(z["sid"] + z["date"].str[:7])[0]
    r = np.random.default_rng(7)
    pick = lambda d, n: np.concatenate([r.choice(np.flatnonzero(day == x), n, replace=False) for x in d])
    Q = pick(days[days >= SPLIT][::4], 250)
    say("library", len(L), "questions", len(Q))
    near = A.nearest(X[L], X[Q], block[L])
    say("found")
    res = {"library": len(L), "asked": len(Q), "horizons": {}}
    small = z.iloc[L][["ticker", "date", *[f"{k}_{h}" for h in hs for k in ("ret", "avg", "up", "dn")]]].reset_index(drop=True)
    for h in hs:
        q, got = z.iloc[Q], {k: np.where(near >= 0, small[f"{k}_{h}"].to_numpy(float)[near], np.nan) for k in ("ret", "avg", "up", "dn")}
        d = day[Q]
        ex, mean = q[f"avg_{h}"].to_numpy(float), np.nanmean(got["avg"], 1)
        better = np.where(np.isfinite(ex), ex > pd.Series(ex).groupby(d).transform("median").to_numpy(), np.nan)
        better = np.where(np.isfinite(ex), better, np.nan).astype(float)
        row = {"order": P.sure(P.order(mean, better, d), h), "up": P.sure(P.order(np.nanmean(got["up"], 1), q[f"up_{h}"].to_numpy(float), d), h), "down": P.sure(P.order(np.nanmean(got["dn"], 1), q[f"dn_{h}"].to_numpy(float), d), h)}
        lo, hi, ret = np.nanquantile(got["ret"], .1, 1), np.nanquantile(got["ret"], .9, 1), q[f"ret_{h}"].to_numpy(float)
        fin = np.isfinite(ret)
        row["held"] = {"said": .8, "was": round(float(((ret >= lo) & (ret <= hi))[fin].mean()), 4), "below": round(float((ret < lo)[fin].mean()), 4), "above": round(float((ret > hi)[fin].mean()), 4)}
        five = A.tenths(mean, d, 5)
        row["fifths"] = [round(float(np.nanmean(ex[five == k])), 5) for k in range(1, 6)]
        row["top"], row["bottom"] = sure(pd.Series(ex[five == 5]).dropna(), pd.Series(d)[five == 5][np.isfinite(ex[five == 5])], h), sure(pd.Series(ex[five == 1]).dropna(), pd.Series(d)[five == 1][np.isfinite(ex[five == 1])], h)
        res["horizons"][h] = row
        say(h, row["order"], row["held"], row["fifths"])
    # what the evening job reads: every second day of the library is enough to find 200 like cases
    some = np.isin(day[L], days[::2])
    pd.concat([small[some].reset_index(drop=True).astype({f"{k}_{h}": "float32" for h in hs for k in ("ret", "avg", "up", "dn")}), pd.DataFrame(X[L][some], columns=[f"x{i}" for i in range(X.shape[1])])], axis=1).to_parquet(Path(out) / "alike.parquet", index=False)
    return res


def waves_of(c: np.ndarray, own: np.ndarray, sd: np.ndarray, h: int) -> list[tuple[int, int]]:
    """With hindsight: (start, peak) of every large rise of one stock within h sessions; they do not overlap. For falls give 1/c and -own."""
    T, out, t = len(c), [], 0
    top = pd.Series(c[::-1]).rolling(h, min_periods=1).max().to_numpy()[::-1]
    far = pd.Series(own[::-1]).rolling(h, min_periods=1).max().to_numpy()[::-1]
    top, far = np.r_[top[1:], np.nan], np.r_[far[1:], np.nan]
    with np.errstate(all="ignore"):
        big = (top / c - 1 >= A.SIZES[h] - A.EDGE) & (far - own >= A.OWN * sd * h ** .5 - A.EDGE)
    for k in np.flatnonzero(big):
        if k < t:
            continue
        p = k + 1 + int(np.nanargmax(c[k + 1: k + 1 + h]))
        s = k + int(np.nanargmin(c[k:p]))
        p = s + 1 + int(np.nanargmax(c[s + 1: s + 1 + h]))
        out.append((s, p))
        t = p
    return out


def detection(src: str, h: int, say=print) -> list[dict]:
    """How early each stage finds the waves that came, how much of them was left, how many it missed, and how often it was wrong."""
    from barstore.system.detectors import Data
    D = Data(src, start="2012-06-01")
    b, name = W.base(D.c, D.spy), CAT[h]
    x = W.category(name, D.c, D.v, b)
    ok = F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy() & (np.array(D.I) >= "2014-01-01")[:, None]
    C, O, H, L, own, sd = (v.to_numpy("float32") for v in (D.c, D.o, D.h, D.l, b["own"], b["sd"]))
    doubted, lost_at = (D.doubted if D.doubted is not None else np.zeros((D.T + 1, D.N), "int32")), A.unproven(D)
    x = {k: {"stage": v["stage"]} for k, v in x.items()}                                          # the rest of the tables is not needed and large
    T_, N_, I_ = D.T, D.N, D.I
    high_of = {1: D.c.rolling(20).max().to_numpy("float32"), -1: D.c.rolling(20).min().to_numpy("float32")}
    D = SimpleNamespace(T=T_, N=N_, I=I_)
    del b
    fast, cut, out = W.CATEGORIES[name][1], int(np.searchsorted(D.I, SPLIT)), []
    say("prices", h)
    for s in (1, -1):
        c, o = C ** s, own * s
        found = [(j, a, p) for j in range(D.N) if ok[:, j].any() for a, p in waves_of(c[:, j], o[:, j], sd[:, j], h) if ok[a, j]]
        found = pd.DataFrame(found, columns=["j", "a", "p"])
        a_, j_ = found["a"].to_numpy(), found["j"].to_numpy()
        fit = a_ < D.T - h
        sound = doubted[np.minimum(a_ + h + 1, D.T), j_] == doubted[a_ + 1, j_]                      # a wave across a doubtful price may be none
        sound &= np.minimum(a_ + h, D.T - 1) <= lost_at[j_]
        whole, unknown = fit & sound, int((fit & ~sound).sum())
        found = found[whole].reset_index(drop=True)
        t, j = np.nonzero(ok)
        fine = t < D.T - h - 1
        t, j = t[fine], j[fine]
        near = {k: np.full(C.shape, np.nan, "float32") for k in ("hit", "wrong")}
        step = 400_000
        for i in range(0, len(t), step):
            f = A.follow({"open": O, "high": H, "low": L}, own, sd, t[i:i + step], j[i:i + step], horizons=(h,), doubted=doubted, lost_at=lost_at)
            near["hit"][t[i:i + step], j[i:i + step]], near["wrong"][t[i:i + step], j[i:i + step]] = (f[f"up_{h}"], f[f"dn_{h}"]) if s > 0 else (f[f"dn_{h}"], f[f"up_{h}"])
        high = high_of[s]
        new = (C == high) & np.isfinite(high)
        on = {"formation": x[s]["stage"] == W.FORMATION, "ignition": x[s]["stage"] == W.IGNITION, "expansion": x[s]["stage"] == W.EXPANSION, "maturity": x[s]["stage"] == W.MATURITY, "first new 20-day close": new,
              "a random day": np.random.default_rng(3).random(C.shape) < .03}
        day = np.nanmean(np.where(ok, near["hit"], np.nan), 1)
        for stage, g in on.items():
            g = g & ok
            begin = S.starts(np.where(g, 1, 0), 1) if stage != "a random day" else g
            nxt = np.full((D.T + 1, D.N), D.T, "int32")
            for i in range(D.T - 1, -1, -1):
                nxt[i] = np.where(g[i], i, nxt[i + 1])
            lead = fast if stage == "formation" else 0                                       # a formation may come before the low it grows from
            at = nxt[np.maximum(found["a"] - lead, 0), found["j"]]
            seen = (at < found["p"]).to_numpy()
            q = found[seen].assign(at=at[seen])
            jj, a, p, d = (q[c].to_numpy() for c in ("j", "a", "p", "at"))
            e = O[np.minimum(d + 1, D.T - 1), jj] ** s
            full, left = c[p, jj] / c[a, jj] - 1, c[p, jj] / e - 1
            worst = np.array([np.nanmin((L if s > 0 else H)[u + 1: v + 1, w]) for u, v, w in zip(d, p, jj)]) ** 1.0 if len(q) else np.array([])
            hurt = worst / O[np.minimum(d + 1, D.T - 1), jj] - 1 if s > 0 else -(np.array([np.nanmax(H[u + 1: v + 1, w]) for u, v, w in zip(d, p, jj)]) / O[np.minimum(d + 1, D.T - 1), jj] - 1) if len(q) else worst
            share = np.clip(left / full, -1, 1.5)
            for period, lo, hi in (("learn", 0, cut), ("check", cut, D.T)):
                m, w_all = (a >= lo) & (a < hi), ((found["a"] >= lo) & (found["a"] < hi)).to_numpy()
                bt, bj = np.nonzero(begin)
                u = (bt >= lo) & (bt < hi)
                hit, wrong = near["hit"][bt[u], bj[u]], near["wrong"][bt[u], bj[u]]
                f = lambda v, n=4: None if not len(v) or not np.isfinite(np.nanmedian(v)) else round(float(np.nanmedian(v)), n)
                out.append({"h": h, "side": s, "stage": stage, "period": period, "waves": int(w_all.sum()), "found": round(float(seen[w_all].mean()), 4), "after": f((d - a)[m], 1), "late_share": f(((d - a) / (p - a))[m]), "left": f(share[m]), "worst": f(hurt[m]),
                            "signals": int(np.isfinite(hit).sum()), "right": round(float(np.nanmean(hit)), 4), "wrong_way": round(float(np.nanmean(wrong)), 4), "any_day": round(float(np.nanmean(day[bt[u]])), 4), "size": f(full[m]), "unknown_waves": unknown, "unknown_signals": int((~np.isfinite(hit)).sum())})
        say(h, s, len(found), "waves")
    return out


GROUPS = {"rise": "made a large rise", "fall": "made a large fall", "neither": "made neither", "failed": "formed a rise that failed"}


def winners(root, out, say=print) -> dict:
    """What stocks looked like before a large move, against others of the same day, the same fifth of swings and the same third of dollars traded. In places (0 to 100): plus 5 means 5 places higher."""
    res = {}
    for h, cat in CAT.items():
        z = rows(root, out, list(dict.fromkeys([*A.P.USED, "dollars"])), [f"state_{h}"], [*A.EXTRA, f"{cat}_up_stage", f"{cat}_dn_stage"], [f"up_{h}", f"dn_{h}"])
        ok = store.usable(z[f"state_{h}"]) & z[f"up_{h}"].notna() & z["vol_21"].notna()
        z = z[ok].reset_index(drop=True)
        up, dn = z[f"up_{h}"] > 0, z[f"dn_{h}"] > 0
        cell = z["date"] + "_" + A.tenths(z["vol_21"].to_numpy(), z["date"].to_numpy(str), 5).astype(str) + "_" + A.tenths(z["dollars"].to_numpy(), z["date"].to_numpy(str), 3).astype(str)
        R = 100 * z.groupby("date")[A.USED].rank(pct=True)
        plain = ~up & ~dn
        base = R.where(plain).groupby(cell).transform("mean")
        gap = R - base
        groups = {"rise": up & ~dn, "fall": dn & ~up, "failed": z[f"{cat}_up_stage"].isin([W.FORMATION, W.IGNITION]) & ~up, "formed and rose": z[f"{cat}_up_stage"].isin([W.FORMATION, W.IGNITION]) & up}
        out_h = {"rows": {k: int(m.sum()) for k, m in groups.items()} | {"neither": int(plain.sum())}, "facts": []}
        for f in A.USED:
            row = {"feature": f}
            for k, m in groups.items():
                for period, w in (("learn", z["date"] < SPLIT), ("check", z["date"] >= SPLIT)):
                    q = gap[f][m & w].dropna()
                    row[f"{k}_{period}"] = {a: round(v, 2) for a, v in (sure(q, z["date"][q.index], h) or {"mean": 0.0, "low": 0.0, "high": 0.0, "p": 1.0}).items()}
            a, b = row["rise_learn"], row["rise_check"]
            c, d = row["fall_learn"], row["fall_check"]
            hold = lambda x, y: x["mean"] * y["mean"] > 0 and x["low"] * x["high"] > 0 and y["low"] * y["high"] > 0
            row["rise_holds"], row["fall_holds"] = hold(a, b), hold(c, d)
            row["sets_apart"] = bool((row["rise_holds"] or row["fall_holds"]) and (a["mean"] - c["mean"]) * (b["mean"] - d["mean"]) > 0 and min(abs(a["mean"] - c["mean"]), abs(b["mean"] - d["mean"])) >= 5)
            out_h["facts"].append(row)
        res[h] = out_h
        say(h, out_h["rows"], "hold for rises", sum(r["rise_holds"] for r in out_h["facts"]), "tell rises from falls", [r["feature"] for r in out_h["facts"] if r["sets_apart"]])
    return res


def moments(z: pd.DataFrame, cat: str, u: str) -> dict[str, np.ndarray]:
    """First session of each moment in the life of a wave. z sorted by security and day, every session."""
    g, sid = z[f"{cat}_{u}_stage"].to_numpy(), z["sid"].to_numpy()
    before = np.r_[0, g[:-1]]
    new = np.r_[True, sid[1:] != sid[:-1]]
    before[new] = 0
    F_ = W.CATEGORIES[cat][1]
    size = z[f"{cat}_{u}_size"]
    by = size.groupby(z["sid"], sort=False)
    gain = size - by.shift(F_)
    faster = ((gain > 0) & (gain > by.shift(F_) - by.shift(2 * F_))).to_numpy()
    growing = (g == W.EXPANSION) & faster
    was = np.r_[False, growing[:-1]] & ~new
    start = lambda code: (g == code) & (before != code)
    # a resumption: expansion that begins after a decay within the last B sessions
    idx = np.arange(len(g))
    last_decay = pd.Series(np.where(g == W.DECAY, idx, np.nan)).groupby(z["sid"].to_numpy(), sort=False).ffill().to_numpy()
    return {"formation": start(W.FORMATION), "ignition": start(W.IGNITION), "acceleration": growing & ~was, "continuation": start(W.EXPANSION), "resumption": start(W.EXPANSION) & (idx - last_decay <= W.CATEGORIES[cat][0]),
            "exhaustion": start(W.MATURITY), "decay": start(W.DECAY), "failure": start(W.FAILED)}


def stages(root, out, cat: str, say=print) -> dict:
    """What followed the first session of each moment over seven horizons, in the direction of the wave; and the same after catalysts."""
    hs = tuple(A.SIZES)
    z = rows(root, out, ["dollars", "e_age", "e_beat", "e_move", "gap_big", "si"], [f"{k}_{h}" for h in hs for k in ("ret", "avg", "state")], [f"{cat}_{u}_{k}" for u in ("up", "dn") for k in ("stage", "size")], [f"{k}_{h}" for h in hs for k in ("up", "dn")], step=1)
    z = z.sort_values(["sid", "date"], kind="stable").reset_index(drop=True)
    say(cat, len(z))
    cost = 2 * E.costs(z["dollars"].to_numpy())
    usual = {(h, k): z[f"{k}_{h}"].where(store.usable(z[f"state_{h}"])).groupby(z["date"]).transform("mean").to_numpy() for h in hs for k in ("up", "dn")}
    res = {"stages": [], "catalysts": []}

    def line(m: np.ndarray, s: int, h: int) -> dict:
        m = m & store.usable(z[f"state_{h}"])
        c = cost[m] + (E.BORROW * h / 252 if s < 0 else 0)
        q = pd.DataFrame({"d": z["date"][m], "net": s * z[f"ret_{h}"][m] - c, "ex": s * z[f"avg_{h}"][m] - c})
        r, (a, b) = {"rows": len(q)}, ("up", "dn") if s > 0 else ("dn", "up")
        r |= {"with": round(float(z[f"{a}_{h}"][m].mean()), 4), "against": round(float(z[f"{b}_{h}"][m].mean()), 4), "with_any": round(float(np.nanmean(usual[h, a][m])), 4), "against_any": round(float(np.nanmean(usual[h, b][m])), 4)} if len(q) else {}
        for p, w in (("learn", q["d"] < SPLIT), ("check", q["d"] >= SPLIT)):
            r[p] = {"net": sure(q["net"][w], q["d"][w], h), "ex": sure(q["ex"][w], q["d"][w], h)}
        return r

    clean = lambda r: {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in r.items()}
    fresh = (z["e_age"] <= 5).to_numpy()
    for s, u in ((1, "up"), (-1, "dn")):
        M = moments(z, cat, u)
        good = fresh & (s * z["e_beat"] > 0).to_numpy() & (s * z["e_move"] > 0).to_numpy()
        news = {"report that fits": good, "other report": fresh & ~good, "no report for 21 sessions": (z["e_age"] > 21).to_numpy(), "15% or more sold short": (z["si"] >= .15).to_numpy(), "a large gap": (z["gap_big"] * s > 0).to_numpy()}
        for name, m in M.items():
            for h in hs:
                res["stages"].append(clean({"category": cat, "wave": s, "stage": name, "h": h, **line(m, s, h)}))
        for name in ("ignition", "continuation"):
            for k, n in news.items():
                for h in (5, 21, 63, 126):
                    res["catalysts"].append(clean({"category": cat, "wave": s, "stage": name, "catalyst": k, "h": h, **line(M[name] & n, s, h)}))
        say(cat, u)
    return res
