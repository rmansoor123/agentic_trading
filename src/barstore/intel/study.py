"""Does any of it work? Four questions, and what followed each state of the market and of industries, 2014 to 2020 first, 2021 to 2026 as the check.
  igniting   of the stocks close to a level, do those that show the signs of formation break out more often than those equally close that do not? And do they then travel further?
  ignition   everything known about a stock near a level in one score, learned on the first years: which of them break out and then travel?
  setups     each opportunity traded by its plan, after costs, against the average stock over the same days
  ranking    within a setup, do the better ranked ones do better? And each score alone, and the rank without it"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.intel import lifecycle as W, setups as S
from barstore.intel import market as K
from barstore.lab import engine as E, evidence as V
from barstore.opportunity import store, waves as P

SPLIT, STEP = "2021-01-01", 5
SIGNS = ("compression", "relative", "pressure")


def sure(x: pd.Series, day: pd.Series, hold: int) -> dict | None:
    b = V.bootstrap(x, day, hold) if len(x) else None
    return None if b is None else {k: round(float(b[k]), 5) for k in ("mean", "low", "high", "p")}


def igniting(name: str, D, b: dict, x: dict, ok: np.ndarray) -> list[dict]:
    """Stocks within one unit of the level and not yet moving: signs seen against not seen, at the same distance from the level (tenths) on the same day, every fifth session."""
    (B, F, _), C, sd = W.CATEGORIES[name], D.c.to_numpy(), b["sd"].to_numpy()
    n, T, out = max(F, 5), D.T, []
    hi, lo = D.h.to_numpy(), D.l.to_numpy()
    for s in (1, -1):
        a = x[s]
        near = ok & (a["room"] >= 0) & (a["room"] <= 1) & (a["size"] < W.QUIET)
        near[np.arange(T) % STEP != 0] = False
        near[T - 1 - max(n, S.HOLD[name]):] = False
        t, j = np.nonzero(near)
        lit = a["stage"] == W.IGNITION
        k = np.vstack([np.zeros((1, lit.shape[1]), "i4"), np.cumsum(lit, 0, dtype="i4")])
        broke = (k[t + n + 1, j] - k[t + 1, j]) > 0
        best = (pd.DataFrame(hi if s > 0 else -lo)[::-1].rolling(S.HOLD[name], min_periods=1).max()[::-1].shift(-1).to_numpy())[t, j]
        far = s * (s * best / C[t, j] - 1) >= 2 * sd[t, j] * S.HOLD[name] ** 0.5 if s > 0 else (-best / C[t, j] - 1) <= -2 * sd[t, j] * S.HOLD[name] ** 0.5
        z = pd.DataFrame({"date": np.array(D.I)[t], "room": np.minimum((a["room"][t, j] * 10).astype(int), 9), "broke": broke.astype(float), "far": far.astype(float), "both": (broke & far).astype(float), "all": a["points"][t, j] >= 2})
        for g in SIGNS:
            z[g] = a[g][t, j]
        for period, w in (("learn", z["date"] < SPLIT), ("check", z["date"] >= SPLIT)):
            q = z[w]
            for sign in ("all", *SIGNS):
                r = {"category": name, "wave": s, "period": period, "sign": sign, "rows": int(q[sign].sum()), "of": len(q)}
                for y in ("broke", "far", "both"):
                    usual = q[~q[sign]].groupby("room")[y].mean()
                    e = q.loc[q[sign], y] - q.loc[q[sign], "room"].map(usual)
                    r[y] = {"with": round(float(q.loc[q[sign], y].mean()), 4), "without": round(float(q.loc[q[sign], "room"].map(usual).mean()), 4), "gap": sure(e, q.loc[q[sign], "date"], n)}
                out.append(r)
    return out


def trades(name: str, D, b: dict, x: dict, ok: np.ndarray, exits=tuple(S.EXITS), kinds=tuple(S.TYPES)) -> pd.DataFrame:
    F, sd = W.CATEGORIES[name][1], b["sd"].to_numpy()
    C = D.c.where(D.o.notna()).to_numpy()
    w = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": C, "atr": np.full(C.shape, np.nan)}
    cost, parts = E.costs(D.dv.to_numpy()), []
    for kind in kinds:
        code = S.TYPES[kind][1]
        for wave in (1, -1):
            a, side = x[wave], S.side_of(kind, wave)
            sig, stop = S.starts(a["stage"], code) & ok, S.stops(kind, wave, C, a["level"], sd, F)
            for e in exits:
                use, target = S.EXITS[e]
                entry = "break" if kind == "before" else "open"
                z = E.simulate(w, sig, side, entry, out=E.Exit(days=S.HOLD[name], stop_at=stop if use else None, target=target), cost=cost, borrow=E.BORROW, wait=S.WAIT[name], level=a["level"])
                bad = z["how"].eq("stopped trading").to_numpy() & D.lost[z["j"]]
                if D.doubted is not None:
                    bad |= D.doubted[z["leave"] + 1, z["j"]] > D.doubted[z["enter"] + 1, z["j"]]
                z = z[z["full"].to_numpy() & ~bad].reset_index(drop=True)
                t, j = z["t"].to_numpy(), z["j"].to_numpy()
                ready = S.readiness(kind, side, C[t, j], a["level"][t, j], sd[t, j], F, a["points"][t, j])
                parts.append(pd.DataFrame({"category": name, "kind": kind, "side": side, "exit": e, "ticker": np.array(D.cols, object)[j], "d": D.I[t], "exit_day": D.I[z["leave"]], "net": z["net"], "ex": z["net"] - E.against_average(z, w, ok, side, entry),
                                           "risk_taken": z["risk"], "cost": z["cost"], "days": z["leave"] - z["enter"], "how": z["how"], "ready": ready}))
    return pd.concat(parts, ignore_index=True)


STATES = ("traded", "unfilled", "repeat", "unresolved")


def candidates(name: str, D, x: dict, sd: np.ndarray, ok: np.ndarray, kinds=tuple(S.TYPES)) -> pd.DataFrame:
    """Everybody who had a setup on an evening, with the exit its plan uses, whatever became of it: traded, unfilled (the price did not come, or no open), repeat (an earlier signal of the same setup was still held), unresolved (the price
    record proves nothing). Evenings whose holding time is not over are left out whole, so the crowd of an evening is never cut by what happened later."""
    F, T = W.CATEGORIES[name][1], D.T
    C = D.c.where(D.o.notna()).to_numpy()
    w = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": C, "atr": np.full(C.shape, np.nan)}
    cost, parts = E.costs(D.dv.to_numpy()), []
    for kind in kinds:
        code = S.TYPES[kind][1]
        for wave in (1, -1):
            a, side, use, entry = x[wave], S.side_of(kind, wave), S.MAIN.get(kind) != "time", "break" if kind == "before" else "open"
            n = S.WAIT[name] if entry == "break" else 1
            sig, stop = S.starts(a["stage"], code) & ok, S.stops(kind, wave, C, a["level"], sd, F)
            sig[max(0, T - n - S.HOLD[name]):] = False
            t, j = np.nonzero(sig)
            z = E.simulate(w, sig, side, entry, out=E.Exit(days=S.HOLD[name], stop_at=stop if use else None), cost=cost, borrow=E.BORROW, wait=n, level=a["level"])
            bad = z["how"].eq("stopped trading").to_numpy() & D.lost[z["j"]] | ~z["full"].to_numpy()
            if D.doubted is not None:
                bad |= D.doubted[z["leave"] + 1, z["j"]] > D.doubted[z["enter"] + 1, z["j"]]
            z = z.assign(state=np.where(bad, "unresolved", "traded"), ex=z["net"] - E.against_average(z, w, ok, side, entry)).set_index(["t", "j"])
            z = z.reindex(pd.MultiIndex.from_arrays([t, j])).reset_index(drop=True)
            lv, came = a["level"][t, j], np.zeros(len(t), bool)
            for k in range(1, n + 1):
                there = np.isfinite(w["open"][t + k, j])
                came |= there if entry == "open" else there & ((w["high"][t + k, j] >= lv) if side > 0 else (w["low"][t + k, j] <= lv))
            fine = came & (np.isfinite(stop[t, j]) if use else True)
            state = z["state"].where(z["state"].notna(), pd.Series(np.select([fine, came], ["repeat", "unresolved"], "unfilled"), z.index))
            sold = z["leave"].fillna(0).astype(int).to_numpy()
            parts.append(pd.DataFrame({"category": name, "kind": kind, "side": side, "ticker": np.array(D.cols, object)[j], "d": D.I[t], "state": state, "end": np.where(z["leave"].notna(), D.I[sold], ""), "days": z["leave"] - z["enter"], "net": z["net"].where(state == "traded"),
                                       "ex": z["ex"].where(state == "traded"), "cost": z["cost"], "ready": S.readiness(kind, side, C[t, j], lv, sd[t, j], F, a["points"][t, j])}))
    return pd.concat(parts, ignore_index=True)


def setup(z: pd.DataFrame, hold: int) -> dict | None:
    """One setup and exit: both periods, and what the numbers allow to be said."""
    a, b = z[(z["d"] < SPLIT) & (z["exit_day"] < SPLIT if "exit_day" in z else True)], z[z["d"] >= SPLIT]
    if min(len(a), len(b)) < 200:
        return None
    f = lambda q: {"trades": len(q), "net": round(float(q["net"].mean()), 5), "win": round(float((q["net"] > 0).mean()), 4), "ex": sure(q["ex"], q["d"], hold), "gain": round(float(q.loc[q["net"] > 0, "net"].mean()), 5), "loss": round(float(q.loc[q["net"] <= 0, "net"].mean()), 5)}
    return {"learn": f(a), "check": f(b), "all": f(z)}


def grade(r: dict | None) -> str:
    """supported: ahead of the average stock after costs in both periods, each by more than luck explains. against: behind it in both. The rest is open."""
    if r is None or not (r["learn"]["ex"] and r["check"]["ex"]):
        return "few"
    a, b = r["learn"]["ex"], r["check"]["ex"]
    if a["low"] > 0 and b["low"] > 0:
        return "supported"
    return "against" if a["mean"] < 0 and b["mean"] < 0 else "open"


def ranking(z: pd.DataFrame, hold: int) -> dict:
    """The best fifth of an evening by a score against the other setups of the same evening, in points a trade. z: everybody with a setup (`candidates`), so that places do not depend on who was filled later."""
    z = z[z.groupby("d")["d"].transform("size") >= 10].reset_index(drop=True)
    out, month = {}, z["d"]
    cols = {**{k: (100 - z[k] if k == "risk" else z[k]) for k in S.SCORES}, "rank": z["rank"], **{f"without {k}": S.rank(z, k) for k in S.SCORES}}
    for k, s in cols.items():
        top = s.groupby(month).rank(pct=True) > .8
        rest = z["ex"].where(~top & s.notna()).groupby(month).mean()
        gap, top = (z["ex"] - month.map(rest)), top & z["ex"].notna()
        top &= gap.notna()
        gap = gap[top]
        out[k] = {p: sure(gap[w[top]], z.loc[top, "d"][w[top]], hold) for p, w in (("learn", z["d"] < SPLIT), ("check", z["d"] >= SPLIT))}
        out[k]["top_ex"] = {p: sure(z.loc[top & w, "ex"], z.loc[top & w, "d"], hold) for p, w in (("learn", z["d"] < SPLIT), ("check", z["d"] >= SPLIT))}
    return out


def near_level(L: pd.DataFrame, name: str, u: str) -> np.ndarray:
    return (L[f"{name}_{u}_room"].between(0, 1) & L[f"{name}_{u}_size"].lt(W.QUIET)).to_numpy()


def ignition(name: str, root) -> dict:
    """{up, dn: weights, the chance in each tenth of the score, and how well it held}. Target: ignites within max(5, F) sessions and travels two usual swings that way within the holding time."""
    h, n, out = S.HOLD[name], max(W.CATEGORIES[name][1], 5), {}
    pieces = ("stage", "size", "room", *SIGNS)
    L = pd.concat([pd.read_parquet(f"{root}/lifecycle/{y}.parquet", columns=["sid", "date", *[f"{name}_{u}_{k}" for u in ("up", "dn") for k in pieces]]) for y in store.years(root)], ignore_index=True)
    L = L.sort_values(["sid", "date"], kind="stable").reset_index(drop=True)
    keep, begin = set(np.sort(L["date"].unique())[::STEP]), np.nonzero(L["sid"].ne(L["sid"].shift()).to_numpy())[0]
    end, i = np.repeat(np.r_[begin[1:], len(L)], np.diff(np.r_[begin, len(L)])), np.arange(len(L))
    use = L["date"].isin(keep).to_numpy()
    q, extra = {}, (*SIGNS, "room")
    for u in ("up", "dn"):
        k = np.r_[0, np.cumsum(L[f"{name}_{u}_stage"].eq(W.IGNITION).to_numpy())]
        near = near_level(L, name, u) & use
        broke = (k[np.minimum(i + 1 + n, end)] - k[np.minimum(i + 1, end)]) > 0
        q[u] = L.loc[near, ["sid", "date"]].assign(broke=broke[near], **{c: L.loc[near, f"{name}_{u}_{c}"].astype("float32") for c in extra})
    parts = {"up": [], "dn": []}
    for y in store.years(root):
        z = store.read(root, features=list(dict.fromkeys([*P.USED, "dollars"])), outcomes=[f"{a}_{h}" for a in ("mfe", "mae", "ret", "avg", "state")], first=y, last=y)
        for u in parts:
            parts[u].append(q[u].merge(z, on=["sid", "date"]))
    for u, s in (("up", 1), ("dn", -1)):
        z = pd.concat(parts[u], ignore_index=True)
        day, far = z["date"].to_numpy(str), P.moves(z, h, True)["up" if s > 0 else "down"].to_numpy()
        y = np.where(np.isfinite(far), far * z["broke"], np.nan)
        X = np.hstack([P.design(z), (z.groupby("date")[list(extra)].rank(pct=True) - .5).to_numpy("float32")])
        days = np.sort(np.unique(day))
        old, new = np.isin(day, days[days < SPLIT][:-(h // STEP + 2)]), day >= SPLIT
        w = P.learn(X[old], y[old], day[old])
        sc = X @ w
        tenth = np.ceil(pd.Series(sc).groupby(day).rank(pct=True).to_numpy() * 10).astype(int)
        share = lambda m: [round(float(np.nanmean(y[m & (tenth == d)])), 4) for d in range(1, 11)]
        cost = 2 * E.costs(z["dollars"].to_numpy()) + (E.BORROW * h / 252 if s < 0 else 0)
        ex = pd.Series(np.where(store.usable(z[f"state_{h}"]), s * z[f"avg_{h}"] - cost, np.nan))
        calm = -z.groupby("date")["vol_21"].rank(pct=True).to_numpy()
        top = lambda m: sure(ex[m & (tenth == 10)], pd.Series(day)[m & (tenth == 10)], h)
        out[u] = {"used": [*P.USED, *extra], "weights": [round(float(v), 6) for v in w], "tenths": share(old), "tenths_check": share(new), "base": round(float(np.nanmean(y[old])), 4), "base_check": round(float(np.nanmean(y[new])), 4),
                  "order": P.sure(P.order(sc[new], y[new], day[new]), h), "order_calm": P.sure(P.order(calm[new], y[new], day[new]), h), "ex": {"learn": top(old), "check": top(new)}, "rows": len(z),
                  "why": [{"feature": [*P.USED, *extra][k], "weight": round(float(w[k]), 4)} for k in np.argsort(-np.abs(w))[:6]]}
    return out


def follow(root) -> dict:
    """What came after the first session of each stage within the holding time: the next stage of the same wave, as shares."""
    out = {}
    for name in W.CATEGORIES:
        cols = [f"{name}_{u}_stage" for u in ("up", "dn")]
        L = pd.concat([pd.read_parquet(f"{root}/lifecycle/{y}.parquet", columns=["sid", "date", *cols]) for y in store.years(root)], ignore_index=True).sort_values(["sid", "date"], kind="stable")
        sid, at = L["sid"].to_numpy(), np.arange(len(L))
        for u in ("up", "dn"):
            g = L[f"{name}_{u}_stage"].to_numpy()
            m = g != W.NONE
            s, a, p = g[m], at[m], sid[m]
            new = np.r_[True, (s[1:] != s[:-1]) | (p[1:] != p[:-1])]
            s, a, p = s[new], a[new], p[new]
            nxt = np.where(np.r_[(p[1:] == p[:-1]) & (a[1:] - a[:-1] <= S.HOLD[name]), False], np.r_[s[1:], 0], 0)
            out[f"{name}_{u}"] = {W.STAGES[k]: {W.STAGES[j]: round(float((nxt[s == k] == j).mean()), 3) for j in range(7) if j != k} | {"n": int((s == k).sum())} for k in range(1, 7)}
    return out


def after_market(root) -> list[dict]:
    """The next 21 and 63 sessions of the S&P 500 and of the average stock after each state of the market."""
    d = pd.concat([store.read(root, features=["m_spy_200", "m_spy_63", "m_above200", "m_vol"], outcomes=[f"{k}_{h}" for h in (21, 63) for k in ("ret", "mkt", "state")], first=y, last=y) for y in store.years(root)], ignore_index=True)
    for h in (21, 63):
        d.loc[~store.usable(d[f"state_{h}"]), f"ret_{h}"] = np.nan
        d[f"mkt_{h}"] = d[f"ret_{h}"] - d[f"mkt_{h}"]                                          # the database holds the stock minus the S&P 500; this is the S&P 500 itself
    g = d.groupby("date").agg({**{k: "first" for k in ("m_spy_200", "m_spy_63", "m_above200", "m_vol")}, **{f"ret_{h}": "mean" for h in (21, 63)}, **{f"mkt_{h}": "median" for h in (21, 63)}})
    g["state"], day = K.regime(g), pd.Series(g.index, g.index)
    out = []
    for s in K.STATES:
        q = g[g["state"] == s]
        out.append({"state": s, "days": len(q), **{f"{k}_{h}": sure(q[f"{k}_{h}"], day[q.index], h) for k in ("ret", "mkt") for h in (21, 63)}, "usual": {f"{k}_{h}": round(float(g[f"{k}_{h}"].mean()), 5) for k in ("ret", "mkt") for h in (21, 63)}})
    return out


def after_groups(D, ok: np.ndarray) -> list[dict]:
    """Members of a group in each state against the average stock over the next 21 and 63 sessions from the next open, before costs. One number a group and day, every fifth session."""
    out, C, O = [], D.c.ffill(), D.o
    for kind, label in (("sector", D.ind_sector), ("industry", D.ind)):
        g = K.groups(D.c, pd.DataFrame(ok, D.c.index, D.c.columns), label)
        first = (np.array(D.I) >= "2014-01-01") & (np.arange(D.T) % STEP == 0)
        for h in (21, 63):
            f = (C.shift(-h) / O.shift(-1) - 1).where(ok).clip(-1, 5)
            f.iloc[-h:] = np.nan
            m = f.T.groupby(pd.Series(label, D.c.columns)).mean().T.reindex(columns=g["state"].columns).sub(f.mean(axis=1), axis=0)
            z = pd.DataFrame({"s": g["state"][first].stack(), "x": m[first].stack()}).dropna().reset_index(level=0, names="d")
            for s in K.GROUPS:
                q = z[z["s"] == s]
                out.append({"kind": kind, "h": h, "state": s, "rows": len(q), "learn": sure(q["x"][q["d"] < SPLIT], q["d"][q["d"] < SPLIT], h), "check": sure(q["x"][q["d"] >= SPLIT], q["d"][q["d"] >= SPLIT], h)})
    return out


def overlap(t: pd.DataFrame, least: float = .25) -> dict:
    """Which strategies name the same stocks. t: n, side, ticker, d. Two strategies of one side are redundant when at least a quarter of the smaller one's stock-weeks are in the other as well;
    a conflict is the same stock and week on opposite sides."""
    week = pd.to_datetime(t["d"]).dt.strftime("%G%V")
    k = {key: set(zip(g["ticker"], week[g.index])) for key, g in t.groupby(["n", "side"])}
    names, same, against = sorted(k), [], []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            both = len(k[a] & k[b])
            share = both / max(1, min(len(k[a]), len(k[b])))
            row = {"a": [int(a[0]), a[1]], "b": [int(b[0]), b[1]], "share": round(share, 3), "both": both}
            if a[1] == b[1] and share >= least:
                same.append(row)
            elif a[1] != b[1] and share >= .05 and a[0] != b[0]:
                against.append(row)
    return {"redundant": sorted(same, key=lambda r: -r["share"]), "conflicts": sorted(against, key=lambda r: -r["share"])[:15]}
