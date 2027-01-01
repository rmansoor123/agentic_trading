"""Phase 5, part B (docs/research/2027-01-01-phase-4-1-and-5-rules.md). No calls.
  run_quant.py factors TESTSET DATABASE OUT            places of the 15 factors for every stock and day -> OUT/factors/YEAR.parquet
  run_quant.py models DATABASE TARGETS OUT H           five answers, year by year on the past -> OUT/scores_H.parquet, OUT/weights_H.json
  run_quant.py judge DATABASE OUT H                    what each score knew and made -> OUT/judge_H.json
  run_quant.py overlap DATABASE OUT                    what repeats, what adds -> OUT/overlap.json
  run_quant.py accounts TESTSET DATABASE OUT           capital-constrained accounts -> OUT/accounts.json, OUT/curves.parquet"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.lab import execution as X  # noqa: E402
from barstore.opportunity import store  # noqa: E402
from barstore.quant import factors as Q, model as L, study as Y  # noqa: E402

t0, what, rest, HOLDS = time.time(), sys.argv[1], sys.argv[2:], (5, 10, 21, 42, 63)
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
dump = lambda p, x: Path(p).write_text(json.dumps(x, allow_nan=False))


def table(out, columns=None, first=0):
    f = [x for x in sorted((Path(out) / "factors").glob("*.parquet")) if int(x.stem) >= first]
    return pd.concat([pd.read_parquet(x, columns=columns) for x in f], ignore_index=True)


def results(root, h, cols, first=0):
    """Results and facts in the order of the factor table: by day, then security."""
    parts = []
    for y in store.years(root):
        if y >= first:
            z = store.read(root, features=["dollars", "vol_21", "si"], outcomes=[f"{c}_{h}" for c in (*cols, "state")], first=y, last=y).sort_values(["date", "sid"], kind="stable")
            bad = ~store.usable(z[f"state_{h}"])
            z.loc[bad, [f"{c}_{h}" for c in cols]] = np.nan
            parts.append(z.drop(columns=[f"state_{h}", "industry"]))
    return pd.concat(parts, ignore_index=True)


if what == "factors":
    from barstore.intel import lifecycle as W
    from barstore.system.detectors import Data
    src, root, out = rest
    D = Data(src, start="2012-06-01")
    b = W.base(D.c, D.spy)
    own = {k: v.to_numpy("float32") for k, v in Q.residuals(D, b).items()}
    days, cols = pd.Index(D.I), pd.Index(D.cols)
    say("residuals")
    (Path(out) / "factors").mkdir(parents=True, exist_ok=True)
    for y in store.years(root):
        z = store.read(root, features=list(dict.fromkeys(Q.NEEDS)), first=y, last=y).sort_values(["date", "sid"], kind="stable").reset_index(drop=True)
        t, j = days.get_indexer(z["date"]), cols.get_indexer(z["ticker"])
        for k, v in own.items():
            z[k] = v[t, j]
        p = Q.places(z)
        x = pd.concat([z[["sid", "ticker", "date", "sector", "beta"]], pd.Series(t, name="session").astype("int32"), p, Q.families(p), pd.DataFrame(Q.tide(z), columns=[f"t_{k}" for k in Q.TIDE])], axis=1)
        x.to_parquet(Path(out) / f"factors/{y}.parquet", index=False)
        say(y, len(x), "known", {k: round(float(Q.signed(z)[k].notna().mean()), 2) for k in ("res_year", "res_back", "beat", "both", "ind_126")})
elif what == "models":
    root, targets, out, h = rest[0], rest[1], rest[2], int(rest[3])
    p = table(out, ["sid", "date", "session", "equal", *Q.INPUTS, *[f"t_{k}" for k in Q.TIDE]])
    z = results(root, h, ("ret", "avg", "mae"))
    if not (p["sid"].equals(z["sid"]) and p["date"].equals(z["date"])):
        raise SystemExit("factors and results are not in the same order")
    T = pd.concat([pd.read_parquet(f, columns=["sid", "date", f"up_{h}", f"dn_{h}"]) for f in sorted((Path(targets) / "targets").glob("*.parquet"))], ignore_index=True)
    T = p[["sid", "date"]].merge(T, on=["sid", "date"], how="left", validate="one_to_one")
    move = np.where(z[f"ret_{h}"].notna(), np.fmax(T[f"up_{h}"], T[f"dn_{h}"]), np.nan)
    A, B = p[list(Q.INPUTS)].to_numpy("float32"), p[[f"t_{k}" for k in Q.TIDE]].to_numpy("float32")
    AB, session, year = np.hstack([A, B]), p["session"].to_numpy(), p["date"].str[:4].astype(int).to_numpy()
    ret, avg, mae = (z[f"{c}_{h}"].to_numpy(float) for c in ("ret", "avg", "mae"))
    yes = lambda x: np.where(np.isfinite(x), x > 0, np.nan)
    del T, z
    res, w = {}, {}
    for name, M_, y, chance in (("ridge", A, avg, False), ("logit", A, yes(avg), True), ("ret", AB, ret, False), ("rose", AB, yes(ret), True), ("move", AB, move, True), ("worst", AB, mae, False)):
        res[name], ww = L.forward(M_, y, session, year, h, chance)
        w[name] = {str(k): [round(float(v), 6) for v in x] for k, x in ww.items()}
        say(h, name)
    pd.concat([p[["sid", "date"]], pd.DataFrame(res)], axis=1)[year >= L.FIRST].to_parquet(Path(out) / f"scores_{h}.parquet", index=False)
    dump(Path(out) / f"weights_{h}.json", {"inputs": [*Q.INPUTS], "tide": list(Q.TIDE), "models": w})
elif what == "judge":
    root, out, h = rest[0], rest[1], int(rest[2])
    p = table(out, None, L.FIRST)
    z = results(root, h, ("ret", "avg", "mae"), L.FIRST)
    s = pd.read_parquet(Path(out) / f"scores_{h}.parquet")
    if not (p["sid"].equals(z["sid"]) and s["sid"].equals(z["sid"]) and s["date"].equals(p["date"])):
        raise SystemExit("tables are not in the same order")
    D, sid, session = Y.Days(p["date"].to_numpy(str)), pd.factorize(p["sid"])[0], p["session"].to_numpy()
    z = z.rename(columns={f"ret_{h}": "ret", f"avg_{h}": "ex", f"mae_{h}": "mae"})
    ex, ret, fifth = z["ex"].to_numpy(float), z["ret"].to_numpy(float), session % L.STEP == 0
    main = [*Q.FAMILIES, "equal"]
    S = {k: p[k].to_numpy(float) for k in (*Q.FACTORS, *main)} | {k: s[k].to_numpy(float) for k in ("ridge", "logit")}
    S["chance"] = np.random.default_rng(h).random(len(p))
    r = {"h": h, "persona": Y.PERSONA[h], "rows": int(np.isfinite(ex).sum()), "skill": {}, "plain": {}, "picks": {}, "turnover": {}, "wait": {}, "groups": {}, "supported": {}, "tops": {}}
    for k, v in S.items():
        r["skill"][k] = Y.skill(D, v, ex, h, fifth)
        if k in (*main, "ridge", "logit", "chance"):
            ok = np.isfinite(v) & np.isfinite(ex) & fifth
            r["plain"][k] = Y.split(D.corr(v, np.clip(ex, -1, 1), ok), h)
            r["picks"][k], r["turnover"][k] = Y.picks(D, z, v, h), Y.change(D, sid, v)
            r["tops"][k] = {n: {side: {q: {a: x[q][a] for a in ("net", "right")} for q in ("early", "late")} for side, x in Y.picks(D, z, v, h, n, False).items()} for n in Y.TOPS}
            r["supported"][k] = Y.supported(r["skill"][k], r["picks"][k])
    say(h, "picks")
    for k in ("equal", "ridge", "logit"):
        r["wait"][k] = {}
        for n in (0, 1, 2, 5):
            v = Y.later(sid, session, S[k], n)
            r["wait"][k][n] = {"skill": Y.split(D.corr(D.rank(v, (ok := np.isfinite(v) & np.isfinite(ex) & fifth)), D.rank(ex, ok), ok), h), "net": {side: {q: x[q]["net"] for q in ("early", "late")} for side, x in Y.picks(D, z, v, h, full=False).items()}}
    say(h, "late entries")
    C = pd.concat([pd.read_parquet(f, columns=["ticker", "date", "market", "dollars", "swings", "report"]) for f in sorted((Path(out).parent / "phase41/conditions").glob("*.parquet")) if int(f.stem) >= L.FIRST], ignore_index=True)
    C = p[["ticker", "date"]].merge(C, on=["ticker", "date"], how="left", validate="one_to_one")
    from barstore.intel import matrix as M
    place = {g: [(n, (C[g] == i).to_numpy()) for i, n in enumerate(M.AXES[g][1])] for g in ("market", "dollars", "swings", "report")} | {"sector": [(n, (p["sector"] == n).to_numpy()) for n in sorted(set(p["sector"].dropna())) if n and n != "Unknown"]}
    at = {k: D.row[k] for k, _, _ in Y.PERIODS}
    for k in ("equal", "ridge", *Q.FAMILIES):
        if k in Q.FAMILIES and Q.FAMILIES[k][2] != h:
            continue
        top = {side: D.best(side * S[k], np.isfinite(S[k]), Y.MAIN) & np.isfinite(ret) for side in (1, -1)}
        r["groups"][k] = []
        for g, values in place.items():
            for name, m in values:
                e = {"group": g, "value": name, "skill": {q: (x and [x["mean"], x["low"], x["high"]]) for q, x in list(Y.skill(D, S[k], ex, h, fifth & m).items())[:2]}}
                for side, word in ((1, "buy"), (-1, "short")):
                    q = top[side] & m
                    net = side * ret[q] - Y.cost(z[q], h, side)
                    e[word] = {"n": int(q.sum()), **{a: (round(float(net[w].mean()), 5) if (w := at[a][q]).sum() >= 100 else None) for a, _, _ in Y.PERIODS}}
                r["groups"][k].append(e)
    say(h, "groups")
    worst = z["mae"].to_numpy(float)
    T = pd.concat([pd.read_parquet(f, columns=["sid", "date", f"up_{h}", f"dn_{h}"]) for f in sorted((Path(out).parent / "phase41/targets").glob("*.parquet")) if int(f.stem) >= L.FIRST], ignore_index=True)
    T = p[["sid", "date"]].merge(T, on=["sid", "date"], how="left", validate="one_to_one")
    move = np.where(np.isfinite(ret), np.fmax(T[f"up_{h}"], T[f"dn_{h}"]), np.nan)
    yes = lambda x: np.where(np.isfinite(x), x > 0, np.nan)
    r["answers"] = {k: {"skill": {q: x for q, x in Y.skill(D, s[k].to_numpy(float), y, h, fifth).items() if q in ("early", "late")}, "calibration": Y.calibration(D, s[k].to_numpy(float), y, chance)} for k, y, chance in
                    (("ridge", ex, False), ("logit", yes(ex), True), ("ret", ret, False), ("rose", yes(ret), True), ("move", move, True), ("worst", worst, False))}
    swing = z["vol_21"].to_numpy(float)
    r["answers"]["move"]["rival"] = {q: x for q, x in Y.skill(D, swing, move, h, fifth).items() if q in ("early", "late")}
    r["answers"]["worst"]["rival"] = {q: x for q, x in Y.skill(D, -swing, worst, h, fifth).items() if q in ("early", "late")}
    a, b = (D.corr(D.rank(S[k], (ok := np.isfinite(S["ridge"]) & np.isfinite(ex) & fifth)), D.rank(ex, ok), ok) for k in ("ridge", "equal"))
    r["ridge_over_equal"] = Y.split((a - b).dropna(), h)
    dump(Path(out) / f"judge_{h}.json", r)
    say(h, {k: [(r["skill"][k][q] or {}).get("mean") for q in ("early", "late")] for k in (*main, "ridge", "logit")}, "gain", r["ridge_over_equal"])
elif what == "overlap":
    root, out = rest
    p = table(out, None, L.FIRST)
    p = p[p["session"] % L.STEP == 0].reset_index(drop=True)
    D, main = Y.Days(p["date"].to_numpy(str)), list(Q.FAMILIES)
    every, names = np.ones(len(p), bool), [*Q.FACTORS, *main]
    R = {k: D.rank(p[k].to_numpy(float), every) for k in names}
    res = {"alike": {"names": names, "corr": [[round(float(D.corr(R[a], R[b], every).mean()), 3) for b in names] for a in names]}, "adds": {}, "without": {}}
    say("alike")
    own = {k: Y.taken_out(D, R[k] , np.column_stack([R[o] for o in main if o != k]), every) for k in main}
    for h in HOLDS:
        z = results(root, h, ("avg",), L.FIRST)
        y = p[["sid", "date"]].merge(z[["sid", "date", f"avg_{h}"]], on=["sid", "date"], how="left", validate="one_to_one")[f"avg_{h}"].to_numpy(float)
        res["adds"][h] = {k: {q: x for q, x in Y.skill(D, own[k], y, h).items() if q in ("early", "late")} for k in main}
        res["without"][h] = {k: {q: x for q, x in Y.skill(D, p[[o for o in main if o != k]].mean(axis=1).to_numpy(float), y, h).items() if q in ("early", "late")} for k in main}
        say(h)
    dump(Path(out) / "overlap.json", res)
elif what == "accounts":
    import multiprocessing as mp
    from barstore.book import account as A
    src, root, out = rest
    p = table(out, ["sid", "ticker", "date", "sector", "beta", *Q.FAMILIES, "equal"], L.FIRST)
    plan = {f"{k} {v[2]}": (p[k].to_numpy("float32"), v[2]) for k, v in Q.FAMILIES.items()}
    for h in (5, 21, 63):
        s = pd.read_parquet(Path(out) / f"scores_{h}.parquet", columns=["sid", "date", "ridge"])
        if not (s["sid"].equals(p["sid"]) and s["date"].equals(p["date"])):
            raise SystemExit("scores are not in the order of the factors")
        plan |= {f"equal {h}": (p["equal"].to_numpy("float32"), h), f"ridge {h}": (s["ridge"].to_numpy("float32"), h)}
    short = pd.concat([pd.read_parquet(f, columns=["date", "ticker", "si"]) for f in sorted(Path(root, "features").glob("*.parquet")) if int(f.stem) >= L.FIRST - 1]).dropna().rename(columns={"si": "share"})
    base = A.load(src, p[["ticker", "date", "beta"]].assign(sector="all", score=p["equal"]), short)
    say("prices", base.close.shape)
    days, names = pd.Index(base.days), pd.Index(base.names[:-1])
    t, j = days.get_indexer(p["date"]), names.get_indexer(p["ticker"])
    good = (t >= 0) & (j >= 0)
    spy = pd.Series(base.close[:, -1], days).pct_change().fillna(0.0)
    move = pd.DataFrame(base.close[:, :-1], days).pct_change(fill_method=None)
    avg = move.where(pd.DataFrame(np.isfinite(base.score), days).shift(1).fillna(False).astype(bool)).mean(axis=1).fillna(0.0)

    def job(a):
        name, side, run = a
        score, h = plan[name]
        m = np.full(base.score.shape, np.nan, "float32")
        m[t[good], j[good]] = score[good]
        M_ = A.replace(base, score=m)
        if run == "random":
            M_ = A.shuffled(M_, h)
        d = A.run(M_, A.Version(name, parts=h, both=side == "both", names=50, least=1, distinct=True), times=0.0 if run == "before costs" else 1.0, delay=int(run == "one day later"), hard=run == "hard borrowing")
        return {"score": name, "side": side, "run": run, **{k: A.measure(d[(d.index >= a_) & (d.index <= b_)], spy, avg) for k, a_, b_ in (*Y.PERIODS, ("all", "2017", "2099"))}}, d["equity"].groupby(d.index.str[:7]).last()
    jobs = [(n, s, r) for n in plan for s in ("both", "buys") for r in ("net", "before costs", "one day later")] + [(n, "both", "hard borrowing") for n in plan] + [(n, s, "random") for n in ("equal 5", "equal 21", "equal 63") for s in ("both", "buys")]
    res, curves = [], {}
    with mp.get_context("fork").Pool(4) as pool:
        for r, c in pool.imap_unordered(job, jobs):
            res.append(r)
            if r["run"] in ("net", "before costs"):
                curves[f"{r['score']}|{r['side']}|{r['run']}"] = c
            if len(res) % 20 == 0:
                say(len(res), "of", len(jobs))
    curves |= {k: (200_000 * (1 + x).cumprod()).groupby(x.index.str[:7]).last() for k, x in (("spy", spy), ("average", avg))}
    dump(Path(out) / "accounts.json", {"first": str(days[0]), "last": str(days[-1]), "equity": 200_000, "names": 50, "runs": res})
    pd.DataFrame(curves).rename_axis("month").reset_index().to_parquet(Path(out) / "curves.parquet", index=False)
say("done")
