"""The 16 hypotheses of Phase 8 and the studies around them (run_phase8.py calls these). Each writes OUT/NAME.json."""
import json
import multiprocessing as mp
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab import evidence as V, execution as X
from barstore.quant import model as L, study as Y
from barstore.regime import groups as G, market as M, outcome as OC, stock as S
from barstore.regime.suit import CONDITION
from barstore.trade import follow as F, portfolio as P, rules as R, study as Z
from barstore.trade.world import World
import run_phase7_ideas as I7
from run_phase7_ideas import WHOLE, alike, compare, cut3, dump, frame, periods

PLAN, HELD = R.USUAL, R.HELD
SEVEN = (("momentum", 63), ("leader", 42), ("pullback", 5), ("breakout", 10), ("emerging", 21), ("emerging", 63), ("reversal", 10), ("catalyst", 10))
DEPTH = 3000


def versus(x: np.ndarray, a: np.ndarray, b: np.ndarray, day: np.ndarray, h: int, draws: int = DEPTH, seed: int = 1) -> dict | None:
    """Mean of x where a minus mean where b; months are drawn together in blocks longer than the holding time, as in lab/evidence.py."""
    ok = np.isfinite(x)
    a, b = a & ok, b & ok
    if a.sum() < 100 or b.sum() < 100:
        return None
    m = pd.factorize(pd.Series(day).str[:7], sort=True)[0]
    n = m.max() + 1
    if n < 24:
        return None
    s = lambda w: (np.bincount(m[w], x[w], minlength=n), np.bincount(m[w], minlength=n).astype(float))
    (sa, na), (sb, nb) = s(a), s(b)
    block = min(n // 4, 3 + h // 21)
    at = (np.random.default_rng(seed).integers(0, n, (draws, int(np.ceil(n / block))))[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n] % n
    with np.errstate(all="ignore"):
        got = sa[at].sum(1) / na[at].sum(1) - sb[at].sum(1) / nb[at].sum(1)
    mean = sa.sum() / na.sum() - sb.sum() / nb.sum()
    got = mean + V.WIDEN * (got[np.isfinite(got)] - mean)
    return {"mean": round(float(mean), 5), "low": round(float(np.quantile(got, .025)), 5), "high": round(float(np.quantile(got, .975)), 5), "p": float((1 + (got - mean >= mean).sum()) / (len(got) + 1)), "n": int(a.sum()), "rest": int(b.sum())}


def both(f, day) -> dict:
    return {k: f(m) for k, m in periods(day).items()}


def ahead(z):
    return z["net"].to_numpy(float) - np.where(z["entry"] == F.OPENED, z["avg"].to_numpy(float), 0.0)


def mean(x, m=None):
    x = np.asarray(x, float)[slice(None) if m is None else m]
    return None if not np.isfinite(x).any() else round(float(np.nanmean(x)), 5)


def sound(q: pd.DataFrame, folder) -> pd.DataFrame:
    """One run once read an empty date that no other run saw. So every table proves itself: each row's date is that of its session, as text and as array."""
    days = pd.read_csv(Path(folder) / "world/days.csv", header=None, dtype=str)[0].to_numpy(str)
    want = days[q["t"].to_numpy(int)]
    if not (q["date"].to_numpy(str) == want).all():
        raise SystemExit("a table was not read as it was written")
    return q.assign(date=pd.Series(want, q.index, dtype=object))


SEVEN_ = None


def rows(out, *cols):
    return sound(pd.read_parquet(Path(out) / "rows.parquet", columns=["date", "t", "j", *cols]), SEVEN_)


def everybody(seven, *cols):
    return sound(I7.everybody(seven, *cols), seven)


def at(W, r, q, *cols):
    """Facts of rows.parquet for the stocks and days of q."""
    i = np.full((W.T, W.N), -1, "int32")
    i[r["t"], r["j"]] = np.arange(len(r))
    k = i[q["t"].to_numpy(int), q["j"].to_numpy(int)]
    if (k < 0).any():
        raise SystemExit("an opportunity without facts")
    return r[list(cols)].iloc[k].reset_index(drop=True)


def load(seven, kind, h, side=1):
    q = pd.read_parquet(Path(seven) / "opps.parquet")
    q = sound(q[q["kind"].ne("watch")], seven)
    q = q[(q["h"] == h) & (q["side"] == side)].reset_index(drop=True)
    return q if kind is None else q[q["kind"].eq(kind)].reset_index(drop=True)


def market(root, seven, out, say):
    """What followed each state of the market, and how steady the states are."""
    m = pd.read_parquet(Path(out) / "regime/market.parquet")
    W = World.load(Path(seven) / "world")
    c, avg, res = np.asarray(W["spy_c"], float), np.asarray(W["avg_c"], float), {}
    use = (m["date"] >= "2017-01-01").to_numpy()
    for what in ("state", "confirmed"):
        s = m[what].to_numpy()
        ep = (pd.Series(s) != pd.Series(s).shift()).cumsum().to_numpy()
        o = res[what] = {"episodes": int(len(set(ep[use]))), "states": {}}
        for i, n in enumerate(M.STATES):
            k = use & (s == i)
            if not k.any():
                continue
            o["states"][n] = {"sessions": int(k.sum()), "episodes": int(len(set(ep[k]))), "length": round(float(k.sum() / len(set(ep[k]))), 1)}
            for h in (5, 21, 63):
                f = np.full(len(c), np.nan)
                f[:-h] = c[h:] / c[:-h] - 1
                g = np.full(len(c), np.nan)
                g[:-h] = avg[h:] / avg[:-h] - 1
                o["states"][n][str(h)] = {p: [mean(f, k & w), mean(g, k & w), int((k & w & np.isfinite(f)).sum())] for p, w in periods(m["date"]).items()}
    # a turn: the first session of a bullish or recovery state after a bearish one (or after stress); right when the fund is higher 42 sessions later and never closed below the low of the 21 sessions before
    s, turn = m["state"].to_numpy(), []
    bear, good = np.isin(s, (*M.BEAR, M.STRESS)), np.isin(s, (*M.BULL, M.RECOVERY))
    last = -99
    for t in np.flatnonzero(use & good):
        if bear[max(t - 21, 0): t].sum() >= 5 and t - last > 42:
            last = t
            low, e = c[t - 21: t].min(), c[t + 1: t + 43]
            firm = next((k for k in range(0, 43) if t + k < len(s) and m["confirmed"].iloc[t + k] in (*M.BULL, M.RECOVERY)), None)
            turn.append({"date": m["date"][t], "state": M.STATES[s[t]], "confirmed_after": firm, "already_up": round(float(c[t] / low - 1), 4), "after_42": round(float(e[-1] / c[t] - 1), 4) if len(e) == 42 else None, "held": bool((e >= low).all())})
    res["turns"] = turn
    dump(out, "market", res)
    say({k: (v["sessions"], v["episodes"], v["21"]) for k, v in res["state"]["states"].items()}, turn)


def turns(root, seven, out, say):
    """1 and 2; for every transition: how often, how early, what was left, and what waiting for the confirmation costs."""
    W, q, r = World.load(Path(seven) / "world"), everybody(seven, "sector", "beta"), rows(out, "r_21", "group")
    z = pd.read_parquet(Path(out) / "turns.parquet")
    idx = np.full((W.T, W.N), -1, "int32")
    idx[q["t"], q["j"]] = np.arange(len(q))
    z["i"] = idx[z["t"], z["j"]]
    z = z[z["i"] >= 0]
    h, D = 42, Y.Days(q["date"].to_numpy(str))
    held = Z.table(W, q, h, 1, HELD)
    made, day = held["net"].to_numpy(float), q["date"].to_numpy(str)
    sec = held["avg"].to_numpy(float)
    res, last = {"turns": {}}, np.asarray(W["last"])
    u = q["sd"].to_numpy(float) * 21 ** .5
    for k, g in z.groupby("turn"):
        i, w = g["i"].to_numpy(), {p: (g["t"] >= (W.day["2017-01-03"] if p == "early" else W.day["2021-01-04"])).to_numpy() & (g["t"] <= (W.day["2020-12-31"] if p == "early" else W.T)).to_numpy() for p in Z.PAIR}
        pick = np.zeros(len(q), bool)
        pick[i] = True
        match = alike(W, q, D, pick, h, held)[0]
        cost = held["cost"].to_numpy(float)
        t, j, after = g["t"].to_numpy(), g["j"].to_numpy(), g["after"].to_numpy()
        full = t + S.WAIT + 21 < W.T
        was = last[t, j] / last[np.maximum(t - 21, 0), j] - 1
        # the same cases bought only once confirmed, sold on the same day
        y = F.enter(W, np.where(after >= 0, np.minimum(t + np.maximum(after, 0), W.T - 1), t), j, 1, h, "now")
        y["how"] = np.where(after >= 0, y["how"], F.EXPIRED)
        x = F.hold(W, np.where(after >= 0, t + np.maximum(after, 0), t), j, 1, h, y, "none", "time", until=t + h)
        late = np.where(np.isin(x["how"], F.OVER), x["ret"] - cost[i], np.where(y["how"] != F.OPENED, 0.0, np.nan))
        late[t + h >= W.T] = np.nan
        sure = after >= 0
        res["turns"][k] = {"name": S.TURNS.get(k, ("Weak group to emerging",))[0], **{p: {"cases": int(m.sum()), "confirmed": mean(sure[m & full]), "lead": None if not (m & sure).any() else float(np.median(after[m & sure])), "same_day": mean((after == 0)[m & sure]), "already": mean(was[m]), "already_units": mean((was / u[i])[m]),
            "net": mean(made[i][m]), "ex": mean((made - sec)[i][m]), "matched": Z.cut(Z.sure((match - cost)[i][m], day[i][m], h)), "if_confirmed": mean(made[i][m & sure]), "if_not": mean(made[i][m & ~sure & full]), "net_waiting": mean(late[m]), "sooner": Z.cut(Z.sure((made[i] - late)[m], day[i][m], h))} for p, m in w.items()}}
        if k == "strength":
            res["1"] = {p: Z.sure((match - cost)[i][m], day[i][m], h) for p, m in w.items()} | {"made": {p: mean(made[i][m]) for p, m in w.items()}}
        if k == "group":
            # the strongest fifth over a month among the stocks of groups that turned in the last 21 sessions and are still good
            f = pd.DataFrame({"t": t, "s": r["r_21"].to_numpy(float)[i], "g": r["group"].to_numpy()[i]})
            top = f.groupby("t")["s"].rank(pct=True).to_numpy() >= .8
            ex = made - sec
            res["2"] = {p: Z.sure(ex[i][m & top], day[i][m & top], h) for p, m in w.items()} | {"made": {p: mean(made[i][m & top]) for p, m in w.items()}}
        say(k, res["turns"][k])
    dump(out, "turns", res)
    say({k: res[k] for k in "12"})


COLS = ("market", "firm", "group", "ahead", "ahead_21", "faster", "quiet", "buying", "d_50", "form")


def facts(W, r, seven, out, q):
    a = at(W, r, q, *COLS)
    wide = np.full((W.T, W.N), np.nan, "float32")
    wide[r["t"], r["j"]] = r["quiet"]
    a["quiet_before"] = wide[np.maximum(q["t"].to_numpy(int) - 1, 0), q["j"].to_numpy(int)]                      # the breakout itself is no longer quiet
    return a.assign(e_beat=q["e_beat"].to_numpy(float), e_move=q["e_move"].to_numpy(float))


def suit(root, seven, out, say):
    """3 to 10 and 16; every strategy in every state of the market and of its group."""
    W, r = World.load(Path(seven) / "world"), rows(out, *COLS)
    spy, first = pd.Series(np.asarray(W["spy_c"]), W.days).pct_change().fillna(0.0), W.day["2017-01-03"]
    res, kept = {"cells": {}, "all": {}, "accounts": {}}, {}
    combos = [(h, s) for h in (5, 10, 21, 42, 63) for s in (1, -1)]
    for h, s in combos:
        q = load(seven, None, h, s)
        z, a = Z.table(W, q, h, s, PLAN), facts(W, r, seven, out, q)
        net, ex, day, kind = z["net"].to_numpy(float), ahead(z), q["date"].to_numpy(str), q["kind"].to_numpy(str)
        per, w = periods(day), "buy" if s > 0 else "short"
        for k in np.unique(kind):
            i = kind == k
            key = f"{k}|{w}|{h}"
            kept[key] = (q[i].reset_index(drop=True), z[i].reset_index(drop=True), a[i].reset_index(drop=True))
            line = lambda m: {p: {"n": int((m & v).sum()), "net": mean(net, m & v), "ex": mean(ex, m & v), "sure": Z.cut(Z.sure(net[m & v], day[m & v], h)) if (m & v).sum() >= 100 else None, "days": int(len(set(day[m & v])))} for p, v in per.items()}
            res["all"][key] = line(i)
            res["cells"][key] = {**{f"market|{n}": line(i & (a["market"] == c).to_numpy()) for c, n in enumerate(M.STATES)}, **{f"group|{n}": line(i & (a["group"] == c).to_numpy()) for c, n in enumerate(G.STATES)}, **{f"form|{n}": line(i & (a["form"] == c).to_numpy()) for c, n in enumerate(S.FORMS)}}
        say(h, w, len(q))
    for n, (k, hs, s, words, f) in CONDITION.items():
        w, parts = "buy" if s > 0 else "short", []
        for h in hs:
            got = [v for key, v in kept.items() if key.endswith(f"|{w}|{h}") and (k is None or key.startswith(k + "|"))]
            q, z, a = (pd.concat([g[i] for g in got], ignore_index=True) for i in range(3))
            on, net, ex, day = np.asarray(f(a), bool), z["net"].to_numpy(float), ahead(z), q["date"].to_numpy(str)
            per = periods(day)
            o = {"h": h, **{p: versus(net[v], on[v], ~on[v], day[v], h) for p, v in per.items()}, "ex": {p: versus(ex[v], on[v], ~on[v], day[v], h) for p, v in per.items()}, "made": {p: mean(net, on & v) for p, v in per.items()}, "made_ex": {p: mean(ex, on & v) for p, v in per.items()}, "made_all": {p: mean(net, v) for p, v in per.items()}, "made_rest": {p: mean(net, ~on & v) for p, v in per.items()},
                 "share": {p: mean(on[v]) for p, v in per.items()}, "days": {p: round(len(set(day[v & on])) / max(len(set(r["date"][(r["date"] <= "2020-12-31") == (p == "early")])), 1), 3) for p, v in per.items()}, "given_up": {p: round(float(np.nansum(net[v & ~on])), 2) for p, v in per.items()}, "kept_sum": {p: round(float(np.nansum(net[v & on])), 2) for p, v in per.items()}}
            if s > 0:                                                                   # the account that trades everything, and the one that waits for its condition
                x = {}
                for name, m in (("all", np.ones(len(q), bool)), ("with the condition", on)):
                    e = P.run(W, frame(q[m].reset_index(drop=True), z[m].reset_index(drop=True), 1), first=first)
                    x[name] = {p: {c: g[c] for c in ("a_year", "fall", "sharpe", "exposure", "held", "same_exposure", "beta", "alpha", "turnover")} for p, (b, c_) in WHOLE.items() if (g := P.measure(e[(e.index >= b) & (e.index <= c_)], spy))}
                res["accounts"][f"{n}|{h}"] = x
            parts.append(o)
        res[n] = {"strategy": k or "every short", "side": w, "words": words, "parts": parts}
        say(n, words, [[(o["h"], p, o[p] and (o[p]["mean"], o[p]["low"], o[p]["n"]), o["made"][p], o["made_all"][p]) for p in Z.PAIR] for o in parts])
    # 16: each year, only states of the market whose finished past cases made money
    x, c, d, b, years = [], [], [], [], {}
    for k, h in SEVEN:
        q, z, a = kept[f"{k}|buy|{h}"]
        t, net, st, yr = q["t"].to_numpy(int), z["net"].to_numpy(float), a["market"].to_numpy(), q["date"].str[:4].to_numpy()
        on = np.ones(len(q), bool)
        for y in sorted(set(yr))[1:]:
            old, now = (t + h + 2 <= t[yr == y].min()) & np.isfinite(net), yr == y
            shut = [int(s_) for s_ in range(len(M.STATES)) if (old & (st == s_)).sum() >= 200 and net[old & (st == s_)].mean() <= 0]
            on[now & np.isin(st, shut)] = False
            years.setdefault(f"{k}|{h}", {})[y] = [M.STATES[s_] for s_ in shut]
        m = yr > "2017"
        x.append(net[m]); c.append(on[m]); d.append(q["date"].to_numpy(str)[m])
    x, c, d = np.concatenate(x), np.concatenate(c), np.concatenate(d)
    per = periods(d)
    res["16"] = {"words": "Each year only the market states that paid before", **{p: versus(x[v], c[v], np.ones(int(v.sum()), bool), d[v], 63) for p, v in per.items()}, "made": {p: mean(x, c & v) for p, v in per.items()}, "made_all": {p: mean(x, v) for p, v in per.items()}, "share": {p: mean(c[v]) for p, v in per.items()}, "closed": years}
    say("16", {k: v for k, v in res["16"].items() if k != "closed"})
    dump(out, "suit", res)


def touch(W, t, j, h, sd):
    """As phase 8 judged it, kept to measure what its fault changed: a stock without a price after the entry became a wave that failed. Since phase 8.1 waves() uses regime/outcome.py. From the next open on: first session (1..h) on which the price was one unit up, three quarters down, one unit down; best and worst in units; whether the whole time has passed with an entry."""
    O, H, Lo = (np.asarray(W[k]) for k in ("open", "high", "low"))
    T, n = W.T, len(t)
    e = np.where(t + 1 < T, O[np.minimum(t + 1, T - 1), j], np.nan).astype("float32")
    u = (sd * h ** .5).astype("float32")
    up, dn, far = (np.zeros(n, "int16") for _ in range(3))
    best, worst = np.zeros(n, "float32"), np.zeros(n, "float32")
    with np.errstate(all="ignore"):
        for k in range(1, h + 1):
            d = np.minimum(t + k, T - 1)
            a, b = (H[d, j] / e - 1) / u, (Lo[d, j] / e - 1) / u
            best, worst = np.fmax(best, a), np.fmin(worst, b)
            up[(up == 0) & (a >= 1)], dn[(dn == 0) & (b <= -.75)], far[(far == 0) & (b <= -1)] = k, k, k
    bad = (np.asarray(W["doubted"])[np.minimum(t + h + 1, T), j] != np.asarray(W["doubted"])[np.minimum(t + 2, T), j])
    ok = np.isfinite(e) & np.isfinite(u) & (u > 0) & (t + h < T) & ~bad
    return up, dn, far, best, worst, ok


WAVE_FACTS = ("month", "quarter", "half", "ahead", "own", "faster", "quiet", "buying", "v_1", "r_1", "d_50", "d_200", "g_21", "g_63")


def waves(root, seven, out, say, h):
    """11 and 12; formations of the wave of this holding time: seven questions, lists, missed waves, controls."""
    from barstore.alpha import board as B
    h = int(h)
    W, r = World.load(Path(seven) / "world"), rows(out, *WAVE_FACTS, "group", "market")
    q = everybody(seven, "sector", "beta", "catalyst_dir", "e_age", f"large_{h}")
    t, j, sd = q["t"].to_numpy(int), q["j"].to_numpy(int), q["sd"].to_numpy(float)
    st = np.asarray(W[f"{B.WAVE[h]}_up"])
    form, lit = st[t, j] == 1, st == 2
    start = form & (st[t - 1, j] != 1)
    y_ = OC.follow(W, t, j, h, sd)
    up, dn, far, best, worst, ok = (y_[k] for k in ("up", "dn", "far", "best", "worst", "whole"))
    good = OC.right(y_["how"])                                                           # target before invalidation
    some = ((up > 0) | (far > 0)) & (y_["how"] != OC.NOT_OVER)
    moved = np.where(some, 1.0, np.where(ok, 0.0, np.nan))
    way = np.where(some & (up != far), (up > 0) & ((far == 0) | (up < far)), np.nan)
    k_ = np.vstack([np.zeros((1, W.N), "i4"), np.cumsum(lit, 0, dtype="i4")])
    end = np.minimum(t + h + 1, W.T)
    fire = np.where(ok, k_[end, j] - k_[t + 1, j] > 0, np.nan)
    say("outcomes", int(start.sum()))
    D, day = Y.Days(q["date"].to_numpy(str)), q["date"].to_numpy(str)
    failed = np.asarray(W["micro_up"]) == 7
    f_ = np.vstack([np.zeros((1, W.N), "i4"), np.cumsum(failed, 0, dtype="i4")])
    back = (f_[t, j] - f_[np.maximum(t - 10, 0), j] > 0)
    place = lambda v: np.nan_to_num(D.rank(v, np.isfinite(v)) / np.bincount(D.code, minlength=D.n)[D.code])
    c = lambda k: r[k].to_numpy(float)
    X_ = np.column_stack([*[np.nan_to_num(c(k) - .5) for k in ("month", "quarter", "half", "quiet", "buying")], *[place(c(k)) for k in ("ahead", "own", "v_1", "r_1", "d_50", "d_200", "g_21", "g_63")], c("faster") - .5, np.isin(r["group"], G.GOOD) - .5, np.isin(r["group"], G.WEAK) - .5, np.isin(r["market"], M.BULL) - .5, np.isin(r["market"], M.BEAR) - .5,
                          np.isin(r["market"], M.BULL) * np.isin(r["group"], G.GOOD) * 1.0, np.nan_to_num(c("month") - c("half")) * (c("half") < .5), back * 1.0, np.nan_to_num(q["catalyst_dir"].to_numpy(float)), (q["e_age"].to_numpy(float) <= 10) * 1.0, np.nan_to_num(q[f"large_{h}"].to_numpy(float) - .5), place(sd)]).astype("float32")
    names = ["month", "quarter", "half", "quiet", "buying", "ahead of the market", "ahead of its industry", "volume", "last day", "50-day average", "200-day average", "group 21", "group 63", "faster", "group good", "group weak", "market bullish", "market bearish", "market and group with it", "speed from a low start", "failed break taken back", "catalyst", "fresh report", "chance of a large move", "usual swing"]
    i = np.flatnonzero(start)
    yr = np.array([int(d[:4]) for d in day[i]])
    targets = {"moves a unit either way": (moved, True), "up when it moves": (way, True), "ignites": (fire, True), "furthest up, units": (np.where(ok, best, np.nan), False), "sessions to the target": (np.where((up > 0) & (y_["how"] != OC.NOT_OVER), up / h, np.nan), False), "furthest against, units": (np.where(ok, worst, np.nan), False), "target before invalidation": (good, True)}
    res, said = {"h": h, "wave": B.WAVE[h], "questions": {}, "n": {}}, {}
    Di = Y.Days(day[i])
    for n, (y, chance) in targets.items():
        s, w = L.forward(X_[i], y[i], t[i], yr, h, chance, first=2018)
        said[n] = s
        k = Y.skill(Di, s.astype(float), y[i], h)
        top = np.argsort(-np.abs(w["next"][:-1]))[:6]
        res["questions"][n] = {"usual": {p: mean(y[i], m) for p, m in periods(day[i]).items()}, "skill": {p: k[p] and [k[p][a] for a in ("mean", "low", "high", "p")] for p in Z.PAIR}, "years": k["years"], "leans_on": [[names[a], round(float(w["next"][a]), 3)] for a in top]}
    say({n: [v["usual"]["late"], v["skill"]] for n, v in res["questions"].items()})
    # the lists of a day
    cases = q.iloc[i].reset_index(drop=True)
    z = Z.table(W, cases, h, 1, PLAN)
    hold = Z.table(W, cases, h, 1, HELD)
    net, ex, per = z["net"].to_numpy(float), ahead(z), periods(day[i])
    chance, plain = said["target before invalidation"].astype(float), cases[f"large_{h}"].to_numpy(float)
    every = np.isfinite(chance)
    g = good[i]
    res["lists"] = {}
    masks = {}
    for k in (10, 20):
        for n, s in (("learned", chance), ("large move alone", plain)):
            m = masks[(n, k)] = Di.best(np.nan_to_num(s, nan=-9), every, k)
            res["lists"][f"{n}, best {k}"] = {p: {"n": int((m & w).sum()), "right": mean(g, m & w), "usual": mean(g, every & w), "recall": round(float(np.nansum(g[m & w]) / max(np.nansum(g[every & w]), 1)), 4), "ignited": mean(fire[i], m & w), "net": mean(net, m & w), "ex": mean(ex, m & w), "held": mean(hold["net"], m & w), "against": mean(worst[i], m & w), "left": mean(best[i], m & w), "sure": Z.cut(Z.sure(net[m & w], day[i][m & w], h))} for p, w in per.items()}
    daily = lambda m, v: pd.Series(np.where((n_ := np.bincount(Di.code[m & np.isfinite(v)], minlength=Di.n)) > 0, np.bincount(Di.code[m & np.isfinite(v)], v[m & np.isfinite(v)], minlength=Di.n) / np.maximum(n_, 1), np.nan), Di.names)
    a, b = masks[("learned", 20)], masks[("large move alone", 20)]
    res["right"] = Y.split((daily(a, g) - daily(b, g)).dropna(), h)
    res["more"] = Y.split((daily(a, net) - daily(b, net)).dropna(), h) | {"made": {p: mean(net, a & w) for p, w in per.items()}}
    say("lists", res["right"], res["more"], res["lists"]["learned, best 20"])
    # against stocks like them without a formation
    third = lambda v: np.nan_to_num(np.floor((D.rank(v, np.isfinite(v)) / np.bincount(D.code, minlength=D.n)[D.code] + .5) * 2.999), nan=1).astype(int)
    key = np.unique((D.code.astype("int64") * 50 + pd.factorize(q["sector"].fillna("Unknown"))[0]) * 9 + third(sd) * 3 + third(q["beta"].to_numpy(float)), return_inverse=True)[1]
    control = ~np.isin(st[t, j], (1, 2)) & ok
    res["controls"] = {}
    for n, y in (("target before invalidation", good), ("moves a unit either way", moved), ("furthest up, units", np.where(ok, best, np.nan)), ("furthest against, units", np.where(ok, worst, np.nan))):
        m = control & np.isfinite(y)
        cnt, s = np.bincount(key, m, minlength=key.max() + 1), np.bincount(key, np.where(m, y, 0), minlength=key.max() + 1)
        d = np.where(cnt[key[i]] >= 5, y[i] - s[key[i]] / np.maximum(cnt[key[i]], 1), np.nan)
        res["controls"][n] = {p: Z.cut(Z.sure(d[w], day[i][w], h)) for p, w in per.items()}
    # waves that were there: first session in 21 from which 1.5 units up followed
    big = np.zeros((W.T, W.N), bool)
    big[t[ok], j[ok]] = best[ok] >= 1.5
    onset = G.first(big, 21)[t, j] & ok
    s0 = np.zeros((W.T, W.N), bool)
    s0[t[start], j[start]] = True
    c0 = np.vstack([np.zeros((1, W.N), "i4"), np.cumsum(s0, 0, dtype="i4")])
    seen = c0[t + 1, j] - c0[np.maximum(t - 10, 0), j] > 0
    later = (c0[np.minimum(t + h // 2 + 1, W.T), j] - c0[t + 1, j] > 0) & ~seen
    wait = np.full(len(q), np.nan)
    for k in range(h // 2, 0, -1):
        wait[later & s0[np.minimum(t + k, W.T - 1), j]] = k
    res["missed"] = {p: {"waves": int((onset & w).sum()), "seen_before": mean(seen[onset & w]), "seen_later": mean(later[onset & w]), "never": mean(~(seen | later)[onset & w]), "delay": None if not (later & onset & w).any() else float(np.nanmedian(wait[later & onset & w])), "formations_that_became_one": mean(np.where(ok, best >= 1.5, np.nan)[start & w])} for p, w in periods(day).items()}
    # what had gone, and what was left, at the start of a formation and at ignition
    low21 = pd.DataFrame(np.asarray(W["last"])).rolling(21, min_periods=5).min().to_numpy()
    fresh = (st[t, j] == 2) & (st[t - 1, j] != 2)
    u = sd * h ** .5
    res["left"] = {n: {p: {"n": int((m & w & ok).sum()), "gone": mean(((np.asarray(W["last"])[t, j] / low21[t, j] - 1) / u), m & w & ok), "left": mean(best, m & w & ok), "against": mean(worst, m & w & ok), "right": mean(good, m & w)} for p, w in periods(day).items()} for n, m in (("formation", start), ("ignition", fresh))}
    was = touch(W, t, j, h, sd)
    was = np.where(was[5], (was[0] > 0) & ((was[1] == 0) | (was[0] < was[1])), np.nan)
    res["outcomes"] = {p: {"formations": int((start & w).sum()), **{OC.WORDS[c]: int((start & w & (y_["how"] == c)).sum()) for c in OC.WORDS}, "before": {"right": int((was[start & w] == 1).sum()), "wrong": int((was[start & w] == 0).sum()), "no label": int(np.isnan(was[start & w]).sum())},
                           "wrong before, no label now": int((start & w & (was == 0) & np.isnan(good)).sum()), "no label before, one now": int((start & w & np.isnan(was) & np.isfinite(good)).sum()), "another label": int((start & w & np.isfinite(was) & np.isfinite(good) & (was != good)).sum())} for p, w in periods(day).items()}
    say("missed", res["missed"], res["left"], res["controls"], res["outcomes"])
    dump(out, f"waves_{h}", res)


def momentum(root, seven, out, say):
    """13 and 14; track A in the account of the Daily Book."""
    from barstore.book import account as A
    W, r = World.load(Path(seven) / "world"), rows(out, "group", "market", "firm")
    q = everybody(seven, "sector", "beta", "momentum", "residual", "cap", "r_126", "m_spy_200")
    names = np.array(W.names)
    src = Path(seven).parents[1] / "testset"
    p = pd.DataFrame({"ticker": names[q["j"]], "date": q["date"], "beta": q["beta"], "sector": "all", "group": q["sector"].astype(str), "score": q["momentum"]})
    Mk = A.load(str(src), p, pd.DataFrame({"date": ["2016-01-04"], "ticker": [names[0]], "share": [.01]}))
    days, cols = pd.Index(Mk.days), pd.Index(Mk.names[:-1])
    t, j = days.get_indexer(p["date"]), cols.get_indexer(p["ticker"])
    good = (t >= 0) & (j >= 0)

    def wide(v):
        m = np.full(Mk.score.shape, np.nan, "float32")
        m[t[good], j[good]] = np.asarray(v, "float32")[good]
        return m
    spy = pd.Series(Mk.close[:, -1], days).pct_change().fillna(0.0)
    d = Mk.close[1:, :-1] / Mk.close[:-1, :-1] - 1
    d = np.where(np.abs(d) < 1.5, d, np.nan)

    def spread(c):
        x = pd.DataFrame(wide(q[c])).rank(axis=1, pct=True).to_numpy()[:-1]
        with np.errstate(all="ignore"):
            return pd.Series(np.nanmean(np.where(x > 2 / 3, d, np.nan), 1) - np.nanmean(np.where(x <= 1 / 3, d, np.nan), 1), days[1:]).fillna(0.0)
    X_ = pd.DataFrame({"market": spy[days[1:]], "small minus large": -spread("cap"), "strong minus weak": spread("r_126"), "jumpy minus calm": spread("vol_21")})
    base, nobody = q["momentum"].to_numpy(float), np.full(Mk.score.shape, np.nan, "float32")
    v = A.Version("m", parts=63, both=False, names=50, distinct=True, exact=True, limits=A.Limits())
    bull = np.isin(r["market"], M.BULL) | np.isin(r["firm"], M.BULL)
    on = lambda s, m: A.replace(Mk, score=wide(np.where(m, s, np.nan)), down=nobody)
    place = lambda s: pd.Series(s).groupby(q["date"]).rank(pct=True).to_numpy()
    jobs = {"as it is": Mk, "bought only in a bullish market": on(base, bull), "only groups that are not weak": on(base, ~np.isin(r["group"], G.WEAK)), "both": on(base, bull & ~np.isin(r["group"], G.WEAK)), "beyond its market and industry (residual)": A.replace(Mk, score=wide(q["residual"])),
            "divided by its swings": A.replace(Mk, score=wide((place(base) - .5) / np.maximum(q["vol_21"].to_numpy(float), .005))), "drawn at random": A.replace(Mk, score=wide(np.random.default_rng(1).random(len(q))))}
    global _job

    def _job(n):
        return n, A.run(jobs[n], v)[["equity", "long", "largest", "sector", "longs", "fees", "traded"]]
    with mp.get_context("fork").Pool(4) as pool:
        got = dict(pool.imap_unordered(_call, list(jobs)))
    say("accounts")
    res, curve = {"accounts": {}}, {}
    for n in jobs:
        o = {}
        for k, (a, b) in WHOLE.items():
            e = got[n][(got[n].index >= a) & (got[n].index <= b)]
            x = e["equity"].pct_change().dropna()
            f = X_.reindex(x.index).fillna(0.0)
            fit = lambda c: np.linalg.lstsq(np.column_stack([np.ones(len(x)), f[c]]), x, rcond=None)[0]
            one, four = fit(["market"]), fit(list(f))
            left = lambda w, c: Y.sure(x - f[c].to_numpy() @ w[1:], x.index.to_numpy(str), 21, 7)
            was, yrs, eq = (e["long"] / e["equity"]).shift(1).reindex(x.index).fillna(0), len(x) / 252, e["equity"] / e["equity"].iloc[0]
            g = lambda s: round(float((1 + s).prod() ** (1 / yrs) - 1), 4)
            la, lb = left(one, ["market"]), left(four, list(f))
            o[k] = {"a_year": g(x), "spy": g(f["market"]), "same_exposure": g(f["market"] * was), "swing": round(float(x.std() * 252 ** .5), 4), "sharpe": round(float(x.mean() / x.std() * 252 ** .5), 3), "fall": round(float((eq / eq.cummax() - 1).min()), 4), "exposure": round(float(was.mean()), 3), "beta": round(float(one[1]), 3),
                    "alpha": la and [round(la[c] * 252, 4) for c in ("mean", "low", "high")] + [la["p"]], "alpha_all": lb and [round(lb[c] * 252, 4) for c in ("mean", "low", "high")] + [lb["p"]], "loads": {c: round(float(w), 3) for c, w in zip(f, four[1:])}, "names": round(float(e["longs"].mean()), 1), "fees": round(float((e["fees"] / e["equity"]).sum() / yrs), 4)}
            if n.startswith("beyond"):
                res.setdefault("13", {"made": {}})[k] = lb
                res["13"]["made"][k] = o[k]["a_year"]
        res["accounts"][n], curve[n] = o, got[n]["equity"]
        say(n, [(o[p_]["a_year"], o[p_]["sharpe"], o[p_]["fall"], o[p_]["exposure"], o[p_]["alpha"][:3], o[p_]["alpha_all"][:3]) for p_ in Z.PAIR])
    c = pd.DataFrame(curve)
    a, b = c["divided by its swings"].pct_change().dropna(), c["as it is"].pct_change().dropna()
    res["14"] = {k: Y.sure(a[m] / a[m].std() * .01 - b[m] / b[m].std() * .01, a.index[m].to_numpy(str), 21, 7) for k, (x, y) in WHOLE.items() if (m := (a.index >= x) & (a.index <= y)).any()} | {"made": {k: res["accounts"]["divided by its swings"][k]["a_year"] for k in Z.PAIR}}
    c.to_parquet(Path(out) / "momentum_curves.parquet")
    dump(out, "momentum", res)
    say(res["13"], res["14"])


def _call(n):
    return _job(n)


def compression(root, seven, out, say):
    """15; track C: does quiet help once something else says which way?"""
    W, q, r = World.load(Path(seven) / "world"), everybody(seven), rows(out, "quiet", "half", "month", "group", "faster", "ahead")
    day, res, D = q["date"].to_numpy(str), {"cells": {}}, None
    per = periods(day)
    quiet, strong = r["quiet"].to_numpy(float) >= 2 / 3, r["half"].to_numpy(float) >= .7
    way = {"nothing else": np.ones(len(q), bool), "strong over half a year": strong, "group is good": np.isin(r["group"], G.GOOD), "its strength accelerates": r["faster"].to_numpy(bool) & (r["ahead"].to_numpy(float) > 0), "all three": strong & np.isin(r["group"], G.GOOD) & r["faster"].to_numpy(bool)}
    for h in (10, 21, 42):
        z = Z.table(W, q, h, 1, HELD)
        ex, net = z["net"].to_numpy(float) - z["avg"].to_numpy(float), z["net"].to_numpy(float)
        u = q["sd"].to_numpy(float) * h ** .5
        big = np.where(np.isfinite(z["mfe"]), np.maximum(z["mfe"].to_numpy(float), -z["mae"].to_numpy(float)) >= u, np.nan)
        for n, m in way.items():
            res["cells"][f"{h}|{n}"] = {p: {k: {"n": int((m & a & w).sum()), "net": mean(net, m & a & w), "ex": mean(ex, m & a & w), "unit_move": mean(big, m & a & w)} for k, a in (("quiet", quiet), ("not quiet", ~quiet))} | {"better": versus(ex[w], (m & quiet)[w], (m & ~quiet)[w], day[w], h)} for p, w in per.items()}
        if h == 21:
            res["15"] = {p: res["cells"]["21|strong over half a year"][p]["better"] for p in Z.PAIR} | {"made": {p: res["cells"]["21|strong over half a year"][p]["quiet"]["net"] for p in Z.PAIR}}
        say(h, {n: [(c["quiet"]["ex"], c["better"]["mean"], c["better"]["low"]) for p, c in res["cells"][f"{h}|{n}"].items()] for n in way})
    dump(out, "compression", res)


def breakouts(root, seven, out, say):
    """Track D: at once, later or on a retest, for all breakouts and for those out of a quiet range in a strong stock."""
    W, q, r = World.load(Path(seven) / "world"), everybody(seven, "sector"), rows(out, "quiet", "ahead")
    t, j, res = q["t"].to_numpy(int), q["j"].to_numpy(int), {}
    usual = pd.DataFrame(W["volume"]).shift(1).rolling(50, min_periods=30).mean().to_numpy("float32")
    x = np.zeros((W.T, W.N), bool)
    with np.errstate(all="ignore"):
        x[1:] = (W["close"][1:] > W["hi20"][:-1]) & (W["volume"][1:] >= 1.5 * usual[1:])
    first = G.first(x, 6)[t, j]
    wide = np.full((W.T, W.N), np.nan, "float32")
    wide[t, j] = r["quiet"]
    fine = first & (wide[t - 1, j] >= 2 / 3) & (r["ahead"].to_numpy(float) > 0)
    for h in (10, 21):
        for name, m in (("all", first), ("quiet before and strong", fine)):
            b = q[m].reset_index(drop=True)
            day = b["date"].to_numpy(str)
            per, u = periods(day), b["sd"].to_numpy(float) * h ** .5
            z = {n: Z.table(W, b, h, 1, p) for n, p in (("now", PLAN), ("later", R.Plan("confirm")), ("retest", R.Plan("retest")))}
            keep = Z.table(W, b, h, 1, HELD)
            best, far = keep["mfe"].to_numpy(float), keep["mae"].to_numpy(float)
            real, false = best >= 1.5 * u, (best < .75 * u) & (far <= -.5 * u)
            res[f"{h}|{name}"] = {"n": {p: int(w.sum()) for p, w in per.items()}, "real": {p: mean(real[w]) for p, w in per.items()}, "false": {p: mean(false[w]) for p, w in per.items()}, "plans": compare(z, "now", day, h, per),
                                  "taken": {n: {"real": mean((a["entry"] == F.OPENED)[real]), "false": mean((a["entry"] == F.OPENED)[false])} for n, a in z.items()}, "waiting": {n: {p: Z.waiting(z["now"], a, per[p]) for p in Z.PAIR} for n, a in z.items() if n != "now"}}
            say(h, name, res[f"{h}|{name}"]["n"], {n: [v["made"][p].get("by_opp") for p in Z.PAIR] for n, v in res[f"{h}|{name}"]["plans"].items()}, {n: v["better"] for n, v in res[f"{h}|{name}"]["plans"].items()}, res[f"{h}|{name}"]["taken"])
    dump(out, "breakouts", res)


def controls(root, seven, out, say):
    """Does the method find what is there, and nothing where nothing is?"""
    W, r, n0 = World.load(Path(seven) / "world"), rows(out, "market", "group", "firm"), 60
    rng, res = np.random.default_rng(5), {"planted": {}, "nothing": {}}
    st = np.zeros(W.T, int)
    st[r["t"]] = r["market"]
    lo = W.day["2017-01-03"]
    for k, h in (("momentum", 63), ("pullback", 5), ("breakout", 10)):
        q = load(seven, k, h)
        net, t, day = Z.table(W, q, h, 1, PLAN)["net"].to_numpy(float), q["t"].to_numpy(int), q["date"].to_numpy(str)
        per = periods(day)
        on = rng.random(len(q)) < .4
        holds = lambda o: all(o[p] and o[p]["low"] > 0 for p in Z.PAIR)
        plant = {s: {p: versus((net + s * on)[v], on[v], ~on[v], day[v], h) for p, v in per.items()} for s in (.015, -.015)}
        false = part = 0
        for i in range(n0):                                                              # the same states, moved along the calendar
            s = np.roll(st[lo:], int(rng.integers(100, W.T - lo - 100)))[t - lo]
            o = {p: versus(net[v], np.isin(s[v], M.BULL), ~np.isin(s[v], M.BULL), day[v], h, 800, i) for p, v in per.items()}
            false += holds(o)
            part += sum(o[p]["low"] > 0 or o[p]["high"] < 0 for p in Z.PAIR if o[p])
        res["planted"][f"{k}|{h}"] = {"gain found": holds(plant[.015]), "loss found": all(plant[-.015][p]["high"] < 0 for p in Z.PAIR), "gain": plant[.015], "loss": plant[-.015]}
        res["nothing"][f"{k}|{h}"] = {"tries": n0, "held": false, "one_period_either_way": round(part / (2 * n0), 3)}
        say(k, h, res["planted"][f"{k}|{h}"]["gain found"], res["planted"][f"{k}|{h}"]["loss found"], res["nothing"][f"{k}|{h}"])
    dump(out, "controls", res)


WORDS = {"1": "Stocks turning from weak to strong beat stocks like them, 42 sessions", "2": "The strongest stocks of a group that turns up beat the average stock, 42", "3": "Momentum, 63: bullish market better than the rest", "4": "Pullback, 5: leading group better", "5": "Breakout, 10: quiet before and strong better",
         "6": "Emerging wave, 21 and 63: accelerating in a rising group better", "7": "Pullback, 5: range or unclear market better", "8": "Reversal, 10: already ahead and above its average better", "9": "Catalyst, 10: surprise, move and group agree better", "10": "Shorts, 21 to 63: bearish market or weak group better",
         "11": "Waves, 42: the learned list is right more often than the chance of a large move alone", "12": "Waves, 42: the learned list makes more", "13": "Residual momentum makes more than market, size, strength and swings explain", "14": "Momentum divided by swings pays better for its risk", "15": "Strong and quiet beats strong and not quiet, 21",
         "16": "Choosing market states by what they paid before"}


def finish(root, seven, out, say):
    """The verdicts, corrected together."""
    js = lambda n: json.loads(Path(out, f"{n}.json").read_text())
    tu, su, wa, mo, co = js("turns"), js("suit"), js("waves_42"), js("momentum"), js("compression")
    got = {"1": [tu["1"]], "2": [tu["2"]], **{k: su[k]["parts"] for k in CONDITION}, "11": [wa["right"] | {"made": wa["more"]["made"]}], "12": [wa["more"]], "13": [mo["13"]], "14": [mo["14"]], "15": [co["15"]], "16": [su["16"]]}
    worst = {k: max(max((x[p]["p"] if x.get(p) else 1.0) for p in Z.PAIR) for x in v) for k, v in got.items()}
    fixed = dict(zip(worst, V.holm(list(worst.values()))))
    res = {}
    for k, v in got.items():
        held = all(x.get(p) and x[p]["low"] > 0 for x in v for p in Z.PAIR) and fixed[k] < .05
        pays = all((x["made"][p] or 0) > 0 for x in v for p in Z.PAIR)
        res[k] = {"n": int(k), "words": WORDS[k], "held": held, "usable": held and pays, "pays": pays, "chance": round(worst[k], 4), "corrected": round(fixed[k], 4), "parts": [{"h": x.get("h"), **{p: x.get(p) and [x[p]["mean"], x[p]["low"], x[p]["high"], round(x[p]["p"], 4)] for p in Z.PAIR}, "made": x["made"]} for x in v]}
        print(k, "HELD" if held else "-", "usable" if res[k]["usable"] else "", res[k]["words"], "|", res[k]["corrected"], [(q["early"] and q["early"][:3], q["late"] and q["late"][:3], q["made"]) for q in res[k]["parts"]])
    dump(out, "verdicts", res)
