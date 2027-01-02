"""The 13 hypotheses of phase 9 (docs/research/2027-01-01-phase-8-1-and-9-rules.md). Each part writes OUT/NAME.json; `finish` corrects them together.
    run_phase9.py PART DATA OUT      PART: accounts, capacity, hedges, waves, finish"""
import json
import multiprocessing as mp
import sys
import time
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
warnings.filterwarnings("ignore")
from barstore.book import account as A, explain as EX  # noqa: E402
from barstore.lab import execution as X, manifest  # noqa: E402
from barstore.quant import model as L, study as Y  # noqa: E402
from barstore.regime import outcome as OC  # noqa: E402
from barstore.trade import follow as F, rules as R, study as Z  # noqa: E402
from barstore.trade.world import World  # noqa: E402

PAIR, NAMES, PARTS, SWING, WINDOW, DRAWS, HEDGE = ("early", "late"), 50, 63, .15, 126, 20, .30
WHOLE = {"early": ("2017-01-01", "2020-12-31"), "late": ("2021-01-01", "2099-01-01")}
LIM = A.Limits()
BASE = A.Version("momentum", parts=PARTS, both=False, names=NAMES, distinct=True, exact=True, limits=LIM)
RISK = replace(BASE, name="risk", limits=replace(LIM, sector=.15), beta=1.0)
INDEX = replace(BASE, name="index", part=HEDGE, limits=replace(LIM, net=2.0))
T0 = time.time()
say = lambda *x: print(f"{time.time() - T0:5.0f}s", *x, flush=True)
rnd = lambda v, n=4: None if v is None or not np.isfinite(v) else round(float(v), n)
four = lambda x: x and [x["mean"], x["low"], x["high"], x["p"]]


def facts(data, *cols):
    q = pd.read_parquet(Path(data, "lab/phase7/all.parquet"), columns=["sid", "date", "t", "j", "sd", "dollars", "vol_21", "si", "sector", "beta", "cap", "momentum", "r_126", *cols])
    return q, World.load(Path(data, "lab/phase7/world"))


def market(data, q, W):
    """The prices of the Daily Book with the momentum score; (Market, wide, factors, sector and swing and size cells)."""
    names = np.array(W.names)
    p = pd.DataFrame({"ticker": names[q["j"]], "date": q["date"], "beta": q["beta"], "sector": "all", "group": q["sector"].astype(str), "score": q["momentum"]})
    M = A.load(str(Path(data, "testset")), p, pd.DataFrame({"date": ["2016-01-04"], "ticker": [names[0]], "share": [.01]}))
    days, cols = pd.Index(M.days), pd.Index(M.names[:-1])
    t, j = days.get_indexer(p["date"]), cols.get_indexer(p["ticker"])
    good = (t >= 0) & (j >= 0)

    def wide(v):
        m = np.full(M.score.shape, np.nan, "float32")
        m[t[good], j[good]] = np.asarray(v, "float32")[good]
        return m
    M.short[:, :-1] = pd.DataFrame(wide(q["si"])).ffill(limit=45).to_numpy()
    spy = pd.Series(M.close[:, -1], days).pct_change().fillna(0.0)
    r = M.close[1:, :-1] / M.close[:-1, :-1] - 1
    r = np.where(np.abs(r) < 1.5, r, np.nan)

    def spread(c):
        x = pd.DataFrame(wide(q[c])).rank(axis=1, pct=True).to_numpy()[:-1]
        return pd.Series(np.nanmean(np.where(x > 2 / 3, r, np.nan), 1) - np.nanmean(np.where(x <= 1 / 3, r, np.nan), 1), days[1:]).fillna(0.0)
    f = pd.DataFrame({"market": spy[days[1:]], "small minus large": -spread("cap"), "strong minus weak": spread("r_126"), "jumpy minus calm": spread("vol_21")})
    return M, wide, f


def measure(d, f, a, b):
    """One account over one period."""
    e = d[(d.index >= a) & (d.index <= b)]
    x = e["equity"].pct_change().dropna()
    g = f.reindex(x.index).fillna(0.0)
    m, yrs, eq = g["market"], len(x) / 252, e["equity"] / e["equity"].iloc[0]
    fit = lambda c: np.linalg.lstsq(np.column_stack([np.ones(len(x)), g[c]]), x, rcond=None)[0]
    one, four_ = fit(["market"]), fit(list(g))
    left = lambda w, c: Y.sure(x - g[c].to_numpy() @ w[1:], x.index.to_numpy(str), 21, 7)
    grow = lambda s: float((1 + s).prod() ** (1 / yrs) - 1)
    was = ((e["long"] + e["short"] + e["hedge"]) / e["equity"]).shift(1).reindex(x.index).fillna(0)
    top = eq.cummax()
    under = (eq < top).to_numpy()
    runs = np.diff(np.flatnonzero(np.diff(np.r_[0, under, 0])))[::2] if under.any() else np.zeros(1)
    month, off = (1 + x).groupby(x.index.str[:7]).prod() - 1, x - m
    la, lb = left(one, ["market"]), left(four_, list(g))
    yr = lambda r_: r_ and [rnd(r_[c] * 252) for c in ("mean", "low", "high")] + [r_["p"]]
    return {"a_year": rnd(grow(x)), "swing": rnd(x.std() * 252 ** .5), "sharpe": rnd(x.mean() / x.std() * 252 ** .5, 3), "sortino": rnd(x.mean() / np.sqrt((np.minimum(x, 0) ** 2).mean()) * 252 ** .5, 3), "fall": rnd((eq / top - 1).min()), "calmar": rnd(grow(x) / -(eq / top - 1).min(), 3), "beta": rnd(one[1], 3),
            "tracking": rnd(off.std() * 252 ** .5), "information": rnd(off.mean() / off.std() * 252 ** .5, 3) if off.std() > 0 else None, "ahead": rnd(grow(x) - grow(m)), "spy": rnd(grow(m)), "same_exposure": rnd(grow(m * was)), "same_exposure_sharpe": rnd((m * was).mean() / (m * was).std() * 252 ** .5, 3), "exposure": rnd(was.mean(), 3), "gross": rnd(((e["long"] - e["short"] + e["hedge"].abs()) / e["equity"]).mean(), 3),
            "turnover": rnd((e["traded"] / e["equity"]).sum() / yrs, 2), "costs": rnd((e["fees"] / e["equity"]).sum() / yrs), "borrowed": rnd((e["borrowed"] / e["equity"]).sum() / yrs), "months_up": rnd((month > 0).mean(), 3), "longest_under": int(runs.max()), "under_now": bool(under[-1]), "alpha": yr(la), "alpha_all": yr(lb), "loads": {c: rnd(w, 3) for c, w in zip(g, four_[1:])},
            "names": rnd(e["longs"].mean(), 1), "shorts": rnd(e["shorts"].mean(), 1), "sector": rnd(e["sector"].max()), "largest": rnd(e["largest"].max())}


def alone(f, a, b):
    m = f["market"][(f.index >= a) & (f.index <= b)]
    e, yrs = (1 + m).cumprod(), len(m) / 252
    return {"a_year": rnd(e.iloc[-1] ** (1 / yrs) - 1), "swing": rnd(m.std() * 252 ** .5), "sharpe": rnd(m.mean() / m.std() * 252 ** .5, 3), "fall": rnd((e / e.cummax() - 1).min())}


def risk_paid(a: pd.Series, b: pd.Series) -> dict:
    """a against b at the same swing in each period (1% a day): better pay for the risk. Cash changes neither."""
    out = {}
    for k, (x, y) in WHOLE.items():
        m = (a.index >= x) & (a.index <= y)
        u, v = a[m], b.reindex(a.index)[m]
        out[k] = Y.sure(u / u.std() * .01 - v / v.std() * .01, a.index[m].to_numpy(str), 21, 7)
    return out


def _call(n):
    return n, _job(n)


def many(f, names, n=6):
    global _job
    _job = f
    with mp.get_context("fork").Pool(n) as pool:
        return dict(pool.imap_unordered(_call, names))


def dump(out, n, x):
    Path(out, f"{n}.json").write_text(json.dumps(x, allow_nan=False, sort_keys=True, indent=0))


def dial(d: pd.DataFrame) -> np.ndarray:
    r = d["equity"].pct_change()
    return np.minimum(1.0, SWING / (r.rolling(WINDOW, min_periods=WINDOW).std() * 252 ** .5)).fillna(1.0).to_numpy()


def dealt(q: pd.DataFrame, seed: int) -> np.ndarray:
    """Momentum scores dealt out again among the stocks of the same day, sector, third of swings and third of size."""
    day = pd.factorize(q["date"])[0]
    third = lambda c: np.minimum((q[c].groupby(day).rank(pct=True).fillna(.5).to_numpy() * 3).astype(int), 2)
    s = q["momentum"].to_numpy(float)
    ok = np.isfinite(s) & (q["dollars"].to_numpy(float) >= LIM.dollars)
    cell = ((day.astype("int64") * 50 + pd.factorize(q["sector"].fillna("Unknown"))[0]) * 9 + third("vol_21") * 3 + third("cap"))[ok]
    i, rng = np.flatnonzero(ok), np.random.default_rng(seed)
    a, b = np.lexsort((np.arange(len(i)), cell)), np.lexsort((rng.random(len(i)), cell))
    out = np.full(len(s), np.nan)
    out[i[a]] = s[i[b]]
    return out


def keep(M, v, m, log=True):
    z = [] if log else None
    return A.run(m, v, log=z), z


def accounts(data, out):
    q, W = facts(data)
    M, wide, f = market(data, q, W)
    say("prices", M.close.shape)
    base, zb = keep(M, BASE, M)
    say("baseline", [measure(base, f, *WHOLE[p])["a_year"] for p in PAIR])
    size = dial(base)
    jobs = {"volatility-adjusted": (replace(M, dial=size), BASE), "risk-constrained": (M, RISK), "by each stock's swings": (M, replace(BASE, swings=True))}
    got = {"baseline": (base, zb), **many(lambda n: keep(M, jobs[n][1], jobs[n][0]), list(jobs), 3)}
    say("variants")
    part = lambda d, p: (d["long"] / d["equity"])[(d.index >= WHOLE[p][0]) & (d.index <= WHOLE[p][1])].mean()
    steady = {}
    for n in ("volatility-adjusted", "risk-constrained"):
        c = np.where(np.asarray(M.days) <= WHOLE["early"][1], *(min(part(got[n][0], p) / part(base, p), 1.0) for p in PAIR))
        steady[f"baseline at the size of: {n}"] = replace(M, dial=c)
    step, A.STEP = A.STEP, .001                                                     # a constant size is followed exactly
    same = many(lambda n: keep(M, BASE, steady[n], False)[0], list(steady), 2)
    A.STEP = step
    rand = many(lambda k: keep(M, BASE, replace(M, score=wide(dealt(q, k))), False)[0][["equity", "long", "short", "hedge", "traded", "fees", "borrowed", "longs", "shorts", "sector", "largest"]], list(range(1, DRAWS + 1)), 6)
    say("random")
    every = {n: d for n, (d, _) in got.items()} | same
    res = {"accounts": {n: {p: measure(d, f, *WHOLE[p]) for p in PAIR} for n, d in every.items()}, "spy": {p: alone(f, *WHOLE[p]) for p in PAIR}}
    rows = {k: {p: measure(d, f, *WHOLE[p]) for p in PAIR} for k, d in rand.items()}
    res["random"] = {p: {c: {"mean": rnd(np.mean(v := [rows[k][p][c] for k in sorted(rows)])), "low": rnd(min(v)), "high": rnd(max(v)), "below": sum(x < res["accounts"]["baseline"][p][c] for x in v)} for c in ("a_year", "sharpe", "fall", "beta", "swing", "exposure")} for p in PAIR}
    ret = {n: d["equity"].pct_change().dropna() for n, d in every.items()}
    mean = pd.concat([rand[k]["equity"].pct_change() for k in sorted(rand)], axis=1).mean(axis=1).dropna()
    gap = (ret["baseline"] - mean).dropna()
    res["hyp"] = {"1": risk_paid(ret["volatility-adjusted"], ret["baseline"]), "2": risk_paid(ret["risk-constrained"], ret["baseline"]), "3": {p: Y.sure(gap[(m := (gap.index >= a) & (gap.index <= b))], gap.index[m].to_numpy(str), 21, 7) for p, (a, b) in WHOLE.items()}}
    res["dial"] = {p: {"mean": rnd(np.mean(x := size[(np.asarray(M.days) >= a) & (np.asarray(M.days) <= b)]), 3), "least": rnd(x.min(), 3), "full": rnd((x >= 1).mean(), 3)} for p, (a, b) in WHOLE.items()}
    mv = EX.moves(M)
    res["explain"] = {}
    for n, (d, z) in got.items():
        x = EX.days(M, d, z, mv)
        res["explain"][n] = {p: EX.summary(x[(x.index >= a) & (x.index <= b)], f[["small minus large", "strong minus weak", "jumpy minus calm"]]) for p, (a, b) in WHOLE.items()}
    res["worst_falls"] = falls(every, f)
    pd.DataFrame({n: d["equity"] for n, d in every.items()}).to_parquet(Path(out, "curves.parquet"))
    dump(out, "accounts", res)
    for n, v in res["accounts"].items():
        say(n, [[v[p][c] for c in ("a_year", "swing", "sharpe", "fall", "beta", "exposure", "turnover", "longest_under")] for p in PAIR])
    say(res["random"], res["hyp"], res["dial"])
    say({n: v for n, v in res["explain"].items()})


def capacity(data, out):
    """Described, not a hypothesis: the baseline with more money. An order is at most book/account.SHARE_OF_DAY of a day's trading and its cost grows with its size."""
    q, W = facts(data)
    M, _, f = market(data, q, W)
    size = [200_000, 2_000_000, 20_000_000, 100_000_000, 500_000_000]
    got = many(lambda e: A.run(M, BASE, equity=float(e)), size, 5)
    res = {str(e): {p: {k: v for k, v in measure(got[e], f, *WHOLE[p]).items() if k in ("a_year", "sharpe", "fall", "costs", "exposure")} for p in PAIR} for e in size}
    dump(out, "capacity", res)
    say(res)


SELLOFFS = {"autumn 2018": ("2018-09-20", "2018-12-24"), "virus 2020": ("2020-02-19", "2020-03-23"), "bear market 2022": ("2022-01-03", "2022-10-12"), "August 2024": ("2024-07-16", "2024-08-05"), "spring 2025": ("2025-02-19", "2025-04-08")}


def falls(every, f):
    c = (1 + f["market"]).cumprod()
    at = lambda s, a, b: rnd(s[s.index <= b].iloc[-1] / s[s.index <= a].iloc[-1] - 1)
    return {w: {"S&P 500": at(c, a, b), **{n: at(d["equity"], a, b) for n, d in every.items()}} for w, (a, b) in SELLOFFS.items()}


def partners(data, q, W, M, wide, k=3, top=150):
    """M.pair: for the strongest stocks of each day, up to k stocks to sell against each, weakest first (rules, part D)."""
    sec = pd.read_parquet(Path(data, "testset/securities.parquet"), columns=["ticker", "industry"]).drop_duplicates("ticker").set_index("ticker")["industry"]
    ind = pd.factorize(pd.Series(M.names[:-1]).map(sec).fillna(""))
    none = list(ind[1]).index("") if "" in ind[1] else -1
    ind, sector = ind[0], M.group
    score, dollars, cap, beta = M.score, M.dollars[:, :-1], wide(q["cap"]), M.beta
    out, why = np.full((*score.shape, k), -1, "int32"), np.zeros(3, int)
    for s in range(len(score)):
        x = score[s]
        ok = np.isfinite(x)
        if ok.sum() < 300:
            continue
        place = pd.Series(np.where(ok, x, np.nan)).rank(pct=True).to_numpy()
        can = ok & (place <= 1 / 3) & (dollars[s] >= 50e6) & np.isfinite(cap[s]) & np.isfinite(beta[s]) & (X.availability(M.short[s, :-1], M.dollars[s, :-1]) == X.EASY) & (np.nan_to_num(M.short[s, :-1], nan=1) < .10)
        size = np.bincount(ind[ok], minlength=ind.max() + 1)
        for i in np.argsort(-np.where(ok & (dollars[s] >= LIM.dollars), x, -np.inf), kind="stable")[:top]:
            if not np.isfinite(cap[s, i]) or not np.isfinite(beta[s, i]):
                continue
            own = ind == ind[i] if ind[i] != none and size[ind[i]] >= 5 else sector == sector[i]
            c = np.flatnonzero(can & own & (cap[s] >= cap[s, i] / 3) & (cap[s] <= cap[s, i] * 3) & (np.abs(beta[s] - beta[s, i]) <= .5))
            why[0 if len(c) else 1] += 1
            c = c[np.lexsort((c, x[c]))][:k]
            out[s, i, :len(c)] = c
    return out, {"found": rnd(why[0] / max(why.sum(), 1), 3)}


def hedges(data, out):
    q, W = facts(data)
    M, wide, f = market(data, q, W)
    pair, found = partners(data, q, W, M, wide)
    say("partners", found)
    half = pd.DataFrame(M.score).rank(axis=1, pct=True).to_numpy()
    both = replace(M, score=np.where(half > .5, M.score, np.nan), down=np.where(half <= .5, -M.score, np.nan))
    jobs = {"long only": (M, BASE, {}), "index hedge": (M, INDEX, {}), "matched short": (replace(M, pair=pair), INDEX, {}), "matched short, hard case": (replace(M, pair=pair), replace(INDEX, recall=21), {"hard": True}),
            "existing long/short": (both, A.Version("ls", parts=PARTS, both=True, names=NAMES, least=1, distinct=True, limits=LIM), {})}

    def go(n):
        z = []
        return A.run(jobs[n][0], jobs[n][1], log=z, **jobs[n][2]), z
    got = many(go, list(jobs), 5)
    ret = {n: d["equity"].pct_change().dropna() for n, (d, _) in got.items()}
    res = {"accounts": {n: {p: measure(got[n][0], f, *WHOLE[p]) for p in PAIR} for n in jobs}, "found": found, "hyp": {"12": risk_paid(ret["index hedge"], ret["long only"]), "13": risk_paid(ret["matched short"], ret["index hedge"])}, "explain": {}}
    mv = EX.moves(M)
    for n in jobs:
        x = EX.days(M, *got[n], mv)
        res["explain"][n] = {p: EX.summary(x[(x.index >= a) & (x.index <= b)]) for p, (a, b) in WHOLE.items()}
        g = got[n][0]
        res["accounts"][n]["matched_share"] = {p: rnd((g["shorts"] / g["longs"].clip(lower=1))[(g.index >= a) & (g.index <= b)].mean(), 3) for p, (a, b) in WHOLE.items()}
    res["worst_falls"] = falls({n: got[n][0] for n in jobs}, f)
    pd.DataFrame({n: got[n][0]["equity"] for n in jobs}).to_parquet(Path(out, "curves_hedges.parquet"))
    dump(out, "hedges", res)
    for n, v in res["accounts"].items():
        say(n, v["matched_share"], [[v[p][c] for c in ("a_year", "swing", "sharpe", "fall", "beta", "gross", "costs", "borrowed")] for p in PAIR], [res["explain"][n][p]["parts"] for p in PAIR], [res["explain"][n][p]["left_over"] for p in PAIR])
    say(res["hyp"])


def waves(data, out):
    from run_phase8_ideas import versus
    q, W = facts(data, "catalyst_dir", "e_age", "large_21", "large_42", "large_63")
    r = pd.read_parquet(Path(data, "lab/phase8/rows.parquet"), columns=["quiet", "buying", "v_1", "faster"])
    D = Y.Days(q["date"].to_numpy(str))
    s, ok = q["momentum"].to_numpy(float), np.isfinite(q["momentum"].to_numpy(float)) & (q["dollars"].to_numpy(float) >= LIM.dollars)
    n_ = np.bincount(D.code[ok], minlength=D.n)
    place = lambda c: np.nan_to_num(D.rank(q[c].to_numpy(float), ok & np.isfinite(q[c].to_numpy(float))) / np.maximum(n_[D.code], 1))
    i = np.flatnonzero(D.best(s, ok, 100))
    strong = D.best(s, ok, 50)[i]
    c, g = q.iloc[i].reset_index(drop=True), r.iloc[i].reset_index(drop=True)
    t, j, sd, day = c["t"].to_numpy(int), c["j"].to_numpy(int), c["sd"].to_numpy(float), c["date"].to_numpy(str)
    Di, yr, per = Y.Days(day), np.array([int(x[:4]) for x in day]), {"early": day <= "2020-12-31", "late": day >= "2021-01-01"}
    old = np.column_stack([place(k)[i] for k in ("sd", "vol_21", "momentum", "r_126")])
    wave = {21: "short", 42: "medium", 63: "medium"}
    res, said, z, hyp = {"n": int(len(i))}, {}, {}, {}
    mean = lambda v, m: rnd(np.nanmean(v[m]), 5) if np.isfinite(v[m]).any() else None
    for h in (21, 42, 63):
        y = OC.follow(W, t, j, h, sd)
        far = np.where(y["whole"], np.maximum(y["best"], -y["worst"]) * sd * h ** .5, np.nan)
        st = np.asarray(W[f"{wave[h]}_up"])[t, j]
        new = np.column_stack([old, *[(st == k) * 1.0 for k in (1, 2, 3, 6, 7)], np.nan_to_num(c[f"large_{h}"].to_numpy(float) - .5), *[np.nan_to_num(g[k].to_numpy(float) - .5) for k in ("quiet", "buying")], np.nan_to_num(np.log(np.clip(g["v_1"].to_numpy(float), .1, 10))), g["faster"].to_numpy(float) - .5, np.nan_to_num(c["catalyst_dir"].to_numpy(float)), (c["e_age"].to_numpy(float) <= 10) * 1.0])
        a, b = (np.maximum(L.forward(x.astype("float32"), far, t, yr, h, first=2018)[0].astype(float), .01) for x in (old, new))
        said[h] = {"A": a, "B": b}
        z[h] = Z.table(W, c, h, 1, R.HELD)
        both = np.isfinite(a) & np.isfinite(b) & np.isfinite(far)
        ic = {k: Di.corr(Di.rank(v, both), Di.rank(far, both), both) for k, v in (("A", a), ("B", b), ("usual swing", sd), ("chance of a large move", c[f"large_{h}"].to_numpy(float)))}
        res[f"order_{h}"] = {k: {p: four(v) for p, v in Y.split(x, h).items()} for k, x in ic.items()}
        res[f"error_{h}"] = {k: {p: mean(np.abs(np.log(v / np.maximum(far, .001))), both & per[p]) for p in PAIR} for k, v in (("A", a), ("B", b))}
        hyp[{21: "4", 42: "5", 63: "6"}[h]] = Y.split((ic["B"] - ic["A"]).dropna(), h)
    say("order", {k: v for k, v in res.items() if k.startswith("order")}, hyp)
    net = z[63]["net"].to_numpy(float)
    daily = lambda m, v: pd.Series(np.where((k := np.bincount(Di.code[m & np.isfinite(v)], minlength=Di.n)) > 0, np.bincount(Di.code[m & np.isfinite(v)], v[m & np.isfinite(v)], minlength=Di.n) / np.maximum(k, 1), np.nan), Di.names)
    know = np.isfinite(said[63]["A"]) & np.isfinite(said[63]["B"])
    high = {k: Di.best(said[63][k], know, 25) | (Di.rank(said[63][k], know) > 0) for k in "AB"}                         # the upper half of the 100
    res["choice"] = {n: {p: {"net": mean(net, m & w), "n": int((m & w).sum())} for p, w in per.items()} for n, m in (("50 strongest", strong & know), ("largest by A", high["A"] & know), ("largest by B", high["B"] & know), ("all 100", know))}
    hyp["7"] = Y.split((daily(high["B"] & know, net) - daily(high["A"] & know, net)).dropna(), 63)
    # a target at the distance that was forecast
    x = F.enter(W, t, j, 1, 63, "now")
    u, cost = sd * 63 ** .5, None
    tg = {}
    for n, target in {"A": said[63]["A"] / u, "B": said[63]["B"] / u, "usual target": None}.items():
        y = F.hold(W, t, j, 1, 63, x, "usual", "target", target=target)
        cost = F.cost(c["dollars"].to_numpy(float), c["vol_21"].to_numpy(float), c["si"].to_numpy(float), 1, y["days"])
        v = np.where(np.isin(y["how"], F.OVER), y["ret"] - cost, np.where((x["how"] != F.OPENED) & (x["how"] != F.WAITING), 0.0, np.nan))
        tg[n] = np.where(know & strong, v, np.nan)
        res.setdefault("target", {})[n] = {p: {"net": mean(tg[n], w), "reached": mean((y["how"] == F.TARGET) * 1.0, w & know & strong), "stopped": mean((y["how"] == F.STOP) * 1.0, w & know & strong)} for p, w in per.items()}
    hyp["8"] = Z.better(tg["B"], tg["A"], day, 63, per)
    # how long to hold
    ahead = {h: (z[h]["net"] - z[h]["avg"]).to_numpy(float) / h for h in (21, 42, 63)}
    for h in ahead:                                                                                      # nothing bought: nothing made and nothing missed
        ahead[h] = np.where((z[h]["net"].to_numpy(float) == 0) & ~np.isfinite(z[h]["avg"].to_numpy(float)), 0.0, ahead[h])
    rel = {k: np.column_stack([said[h][k] / (sd * h ** .5) for h in (21, 42, 63)]) for k in "AB"}
    took = {k: np.where(know & np.isfinite(rel[k]).all(1), np.nan_to_num(rel[k]).argmax(1), -1) for k in "AB"}
    table = np.column_stack([ahead[h] for h in (21, 42, 63)])
    pick = {k: np.where((took[k] >= 0) & strong, table[np.arange(len(t)), np.maximum(took[k], 0)], np.nan) for k in "AB"}
    res["holding"] = {**{f"chosen by {k}": {p: {"a_session": mean(pick[k] * 1e4, w), "share": [mean((took[k] == m) * 1.0, w & strong & know) for m in range(3)]} for p, w in per.items()} for k in "AB"}, **{f"always {h}": {p: {"a_session": mean(np.where(know & strong, ahead[h], np.nan) * 1e4, w)} for p, w in per.items()} for h in ahead}}
    hyp["9"] = Z.better(pick["B"] * 63, ahead[63] * 63, day, 63, per)
    # sizes
    coh = {}
    for k in "AB":
        m = know & strong & np.isfinite(net)
        w = 1 / said[63][k][m]
        coh[k] = pd.Series(np.bincount(Di.code[m], w * net[m], minlength=Di.n) / np.maximum(np.bincount(Di.code[m], w, minlength=Di.n), 1e-9), Di.names)[np.bincount(Di.code[m], minlength=Di.n) > 0]
    coh["even"] = daily(know & strong, net).dropna()
    part = lambda v, p: v[(v.index >= WHOLE[p][0]) & (v.index <= WHOLE[p][1])]
    res["size"] = {k: {p: {"net": rnd(part(v, p).mean(), 5), "swing": rnd(part(v, p).std(), 5), "ratio": rnd(part(v, p).mean() / part(v, p).std(), 3)} for p in PAIR} for k, v in coh.items()}
    hyp["10"] = {p: Y.sure((v := part(coh["B"], p) / part(coh["B"], p).std() * .01 - part(coh["A"], p) / part(coh["A"], p).std() * .01), v.index.to_numpy(str), 63) for p in PAIR}
    # when to enter
    st = np.asarray(W["medium_up"])[t, j]
    on = np.isin(st, (1, 2, 3))
    hyp["11"] = {p: versus(net, strong & on & w, strong & ~on & w, day, 63) for p, w in per.items()}
    res["timing"] = {n: {p: {"net": mean(net, m & strong & w), "n": int((m & strong & w).sum())} for p, w in per.items()} for n, m in (("starting", on), ("other", ~on))}
    res["hyp"] = hyp
    res["made"] = {"7": res["choice"]["largest by B"], "8": res["target"]["B"], "11": res["timing"]["starting"]}
    dump(out, "waves", res)
    for k, v in res.items():
        if not k.startswith("order"):
            say(k, v)


WORDS = {"1": "Volatility-adjusted momentum pays better for its risk", "2": "Risk-constrained momentum does", "3": "Momentum makes more than comparable stocks at random", "4": "Wave facts order the size of moves better, 21", "5": "The same, 42", "6": "The same, 63", "7": "The largest forecasts with wave facts make more than those without", "8": "A target at the distance forecast with wave facts makes more",
         "9": "Holding time chosen by the forecast makes more a session", "10": "Sizes by the forecast with wave facts pay better for their risk", "11": "Momentum with a wave starting makes more", "12": "An index hedge pays better for its risk", "13": "A matched short pays better for its risk than the index"}


def finish(data, out):
    d = {n: json.loads(Path(out, f"{n}.json").read_text()) for n in ("accounts", "hedges", "waves")}
    hyp = {k: v for n in d.values() for k, v in n["hyp"].items()}
    names = sorted(WORDS, key=int)
    chance = Z.corrected([hyp[n] for n in names])
    res = {n: {"words": WORDS[n], "chance": c, "held": bool(Z.holds(hyp[n], c)), **{p: hyp[n].get(p) for p in PAIR}} for n, c in zip(names, chance)}
    dump(out, "verdicts", res)
    for n, v in res.items():
        say(n, v["words"], v["held"], v["chance"], [four(v[p]) for p in PAIR])
    test = Path(data, "testset")
    dump(out, "manifest", manifest.make([Path(data, "lab/phase7/all.parquet"), Path(data, "lab/phase8/rows.parquet"), Path(data, "lab/phase7/world"), test / "bars.parquet", test / "securities.parquet", test / "endings.parquet", test / "doubts.parquet"],
                                        {"names": NAMES, "parts": PARTS, "swing": SWING, "window": WINDOW, "draws": DRAWS, "hedge": HEDGE, "step": A.STEP, "against": A.AGAINST}, {"random": list(range(1, DRAWS + 1)), "ranges": 1}))


if __name__ == "__main__":
    Path(sys.argv[3]).mkdir(parents=True, exist_ok=True)
    {"accounts": accounts, "capacity": capacity, "hedges": hedges, "waves": waves, "finish": finish}[sys.argv[1]](sys.argv[2], sys.argv[3])
