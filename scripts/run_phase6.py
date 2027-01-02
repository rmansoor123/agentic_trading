"""Phase 6 studies (docs/research/2027-01-01-phase-5-1-and-6-rules.md, parts B to E). No calls.
  run_phase6.py engines TESTSET DATABASE QUANT OUT        -> OUT/engines/YEAR.parquet, in the order of QUANT/factors
  run_phase6.py plans TESTSET QUANT OUT H                 -> OUT/plans_H.parquet: what the plan made, both sides
  run_phase6.py learn DATABASE QUANT OUT H                -> OUT/fusion_H.parquet, fusion_weights_H.json
  run_phase6.py judge DATABASE QUANT OUT H                -> OUT/judge_H.json: engines, fusion, ablation, lists, conditions
  run_phase6.py waves DATABASE TARGETS QUANT OUT H        -> OUT/waves_H.json
  run_phase6.py board DATABASE QUANT OUT                  -> OUT/board.json: what every category and class made
  run_phase6.py claims DATABASE QUANT OUT                 -> OUT/claims.json: the twelve hypotheses"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.alpha import board as B, engines as E, fusion as U, plans as P  # noqa: E402
from barstore.intel import lifecycle as W  # noqa: E402
from barstore.lab import evidence as V  # noqa: E402
from barstore.opportunity import store  # noqa: E402
from barstore.quant import factors as Q, model as L, study as Y, waves as QW  # noqa: E402

t0, what, rest, HOLDS = time.time(), sys.argv[1], sys.argv[2:], (5, 10, 21, 42, 63)
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
dump = lambda p, x: Path(p).write_text(json.dumps(x, allow_nan=False))


def years(folder, first=0):
    return [f for f in sorted(Path(folder).glob("*.parquet")) if int(f.stem) >= first]


def many(folder, columns=None, first=0):
    return pd.concat([pd.read_parquet(f, columns=columns) for f in years(folder, first)], ignore_index=True)


def same(a, b):
    if not (len(a) == len(b) and (a["sid"].astype(str).to_numpy() == b["sid"].astype(str).to_numpy()).all() and (a["date"].astype(str).to_numpy() == b["date"].astype(str).to_numpy()).all()):
        raise SystemExit("tables are not in the same order")


def results(root, h, first=0, features=("dollars", "vol_21", "si"), cols=("ret", "avg")):
    parts = [store.read(root, features=list(features), outcomes=[f"{c}_{h}" for c in cols], first=y, last=y).sort_values(["date", "sid"], kind="stable").drop(columns=["industry"]) for y in store.years(root) if y >= first]
    return pd.concat(parts, ignore_index=True).rename(columns={f"ret_{h}": "ret", f"avg_{h}": "ex"})


if what == "engines":
    from barstore.system.detectors import Data
    src, root, quant, out = rest
    D = Data(src, start="2012-06-01")
    b = W.base(D.c, D.spy)
    say("prices")
    x, seen, _ = E.run(D, b)
    say("engines")
    waves = B.wave_states(D, b, {c: W.category(c, D.c, D.v, b) for c in ("micro", "short", "medium")})
    say("waves")
    days, cols = pd.Index(D.I), pd.Index(D.cols)
    (Path(out) / "engines").mkdir(parents=True, exist_ok=True)
    for f in years(Path(quant) / "factors"):
        p = pd.read_parquet(f, columns=["sid", "ticker", "date"])
        t, j = days.get_indexer(p["date"]), cols.get_indexer(p["ticker"])
        z = pd.concat([p[["sid", "date"]], E.table(x, t, j)] + [pd.DataFrame({k: v[t, j] for k, v in seen.items()}), pd.DataFrame({f"{c}_{'up' if s > 0 else 'dn'}_state": v[t, j] for c, y in waves.items() for s, v in y.items()})], axis=1)
        z.to_parquet(Path(out) / f"engines/{f.stem}.parquet", index=False)
        say(f.stem, len(z), "known", {k: round(float(z[f"{k}_cover"].mean()), 2) for k in E.NAMES}, "no answer", {k: round(float(z[f"{k}_dir"].isna().mean()), 3) for k in E.NAMES})
elif what == "plans":
    from barstore.system.detectors import Data
    src, quant, out, h = rest[0], rest[1], rest[2], int(rest[3])
    D = Data(src, start="2014-01-01")
    swing = W.base(D.c, D.spy)["sd"].to_numpy("float32")
    w = {"open": D.o.to_numpy("float32"), "high": D.h.to_numpy("float32"), "low": D.l.to_numpy("float32"), "close": D.c.to_numpy("float32")}
    p = many(Path(quant) / "factors", ["sid", "ticker", "date"], L.FIRST)
    t, j = pd.Index(D.I).get_indexer(p["date"]), pd.Index(D.cols).get_indexer(p["ticker"])
    z = p[["sid", "date"]].copy()
    for s, u in ((1, "buy"), (-1, "short")):
        r = P.follow(w, swing, t, j, s, h)
        z[f"{u}_ret"], z[f"{u}_how"], z[f"{u}_days"] = r["ret"].astype("float32"), r["how"], r["days"]
        say(h, u, {P.WORDS[k]: round(float((r["how"][np.isfinite(r["ret"])] == k).mean()), 3) for k in (1, 2, 3)}, "not filled", round(float((np.isnan(r["ret"])).mean()), 4))
    z.to_parquet(Path(out) / f"plans_{h}.parquet", index=False)
elif what == "learn":
    root, quant, out, h = rest[0], rest[1], rest[2], int(rest[3])
    p = many(Path(quant) / "factors", ["sid", "date", "session", "t_m_spy_200", *Q.INPUTS])
    e = many(Path(out) / "engines", ["sid", "date", *[f"{k}_dir" for k in E.NAMES]])
    z = results(root, h)
    same(p, e), same(p, z)
    y, session, year = z["ex"].to_numpy(float), p["session"].to_numpy(), p["date"].astype(str).str[:4].astype(int).to_numpy()
    del z
    z = pd.concat([p, e.drop(columns=["sid", "date"])], axis=1)
    del p, e
    res, w = {}, {}
    for way in ("learned", "learned_all"):
        res[way], ww = L.forward(U.inputs(z, way), y, session, year, h)
        w[way] = {"inputs": U.names(way), "years": {str(k): [round(float(v), 6) for v in x] for k, x in ww.items()}}
        say(h, way)
    pd.concat([z[["sid", "date"]], pd.DataFrame(res)], axis=1)[year >= L.FIRST].to_parquet(Path(out) / f"fusion_{h}.parquet", index=False)
    dump(Path(out) / f"fusion_weights_{h}.json", w)
elif what == "judge":
    root, quant, out, h = rest[0], rest[1], rest[2], int(rest[3])
    p = many(Path(quant) / "factors", ["sid", "ticker", "date", "session", "sector", "half", "high", "own", *Q.FAMILIES, "equal"], L.FIRST)
    e = many(Path(out) / "engines", ["sid", "date", *[f"{k}_{a}" for k in E.NAMES for a in E.OUT]], L.FIRST)
    z, f, s = results(root, h, L.FIRST), pd.read_parquet(Path(out) / f"fusion_{h}.parquet"), pd.read_parquet(Path(quant) / f"scores_{h}.parquet", columns=["sid", "date", "ridge", "logit"])
    for x in (e, z, f, s):
        same(p, x)
    T_ = many(Path(quant).parent / "phase41/targets", ["sid", "date", f"up_{h}", f"dn_{h}"], L.FIRST)
    T_ = p[["sid", "date"]].merge(T_, on=["sid", "date"], how="left", validate="one_to_one")
    D, sid, session = Y.Days(p["date"].to_numpy(str)), pd.factorize(p["sid"])[0], p["session"].to_numpy()
    ex, ret, fifth = z["ex"].to_numpy(float), z["ret"].to_numpy(float), session % L.STEP == 0
    large = np.where(np.isfinite(ret), np.fmax(T_[f"up_{h}"], T_[f"dn_{h}"]), np.nan)
    say("tables")
    S = {k: e[f"{k}_dir"].to_numpy(float) for k in E.NAMES} | {"average": U.average(e), "count": np.subtract(*U.sides(e)).astype(float), "learned": f["learned"].to_numpy(float), "learned_all": f["learned_all"].to_numpy(float)}
    S |= {f"without {k}": U.average(e, k) for k in E.NAMES}
    rivals = {"half": p["half"], "high": p["high"], "own": p["own"], "equal": p["equal"], "ridge": s["ridge"], "logit": s["logit"], "drift": p["drift"], "swings": z["vol_21"]}
    S |= {k: v.to_numpy(float) for k, v in rivals.items()} | {"chance": np.random.default_rng(h).random(len(p))}
    main = [k for k in S if not k.startswith("without")]
    r = {"h": h, "persona": Y.PERSONA[h], "rows": int(np.isfinite(ex).sum()), "skill": {k: Y.skill(D, v, ex, h, fifth) for k, v in S.items()}, "picks": {}, "tops": {}, "turnover": {}, "supported": {}}
    say("skill")
    for k in main:
        r["picks"][k], r["turnover"][k] = Y.picks(D, z, S[k], h), Y.change(D, sid, S[k])
        r["supported"][k] = Y.supported(r["skill"][k], r["picks"][k])
        if k in (*E.NAMES, *U.WAYS, "chance"):
            r["tops"][k] = {n: {side: {q: {a: x[q][a] for a in ("net", "right")} for q in ("early", "late")} for side, x in Y.picks(D, z, S[k], h, n, False).items()} for n in (5, 10, 20, 50, 100)}
    say("picks")
    day_corr = lambda v: D.corr(D.rank(v, ok), D.rank(ex, ok), ok)
    ok = np.isfinite(ex) & fifth & np.isfinite(S["learned"]) & np.isfinite(S["ridge"])
    base = day_corr(np.nan_to_num(S["average"]))
    r["gain"] = {k: Y.split((day_corr(np.nan_to_num(S[k])) - base).dropna(), h) for k in ("learned", "count", *[f"without {k}" for k in E.NAMES])}
    r["gain"]["engines on top of the factors"] = Y.split((day_corr(S["learned_all"]) - day_corr(S["ridge"])).dropna(), h)
    r["alike"] = {a: {b: round(float(D.corr(D.rank(np.nan_to_num(S[a]), fifth), D.rank(np.nan_to_num(S[b]), fifth), fifth).mean()), 3) for b in (*E.NAMES, "half", "drift", "equal")} for a in E.NAMES}
    r["move"] = {k: {q: x for q, x in Y.skill(D, v, large, h, fifth).items() if q in ("early", "late")} for k, v in {**{k: e[f"{k}_move"].to_numpy(float) for k in E.NAMES}, "swings": z["vol_21"].to_numpy(float)}.items()}
    say("gains")
    up, dn = U.sides(e)
    cover = U.coverage(e)
    c1 = {s_: Y.cost(z, h, s_) for s_ in (1, -1)}
    names = p["date"].to_numpy(str)

    def made(m, side):
        out_ = {}
        for q in ("early", "late"):
            w = m & D.row[q] & np.isfinite(ret)
            out_[q] = {"n": int(w.sum()), "net": Y.sure(side * ret[w] - c1[side][w], names[w], h), "ex": Y.sure(side * ex[w] - c1[side][w], names[w], h), "right": round(float((side * ex[w] > 0).mean()), 4)} if w.sum() >= 100 else None
        return out_
    r["votes"] = {w: {f"{a} for, {b} against": made((yes == a) & (no == b), s_) for a in range(5) for b in range(0, 2) if a or b} for w, s_, yes, no in (("buy", 1, up, dn), ("short", -1, dn, up))}
    d = {k: np.nan_to_num(S[k]) for k in E.NAMES}
    r["pairs"] = {w: {f"{a} + {b}": made((s_ * d[a] >= E.STRONG) & (s_ * d[b] >= E.STRONG), s_) for i, a in enumerate(E.NAMES) for b in E.NAMES[i + 1:]} for w, s_ in (("buy", 1), ("short", -1))}
    say("votes")
    r["age"] = {w: {k: {n: made((s_ * e[f"{k}_run"].to_numpy() >= a) & (s_ * e[f"{k}_run"].to_numpy() <= b), s_) for n, a, b in (("first session", 1, 1), ("2 to 5", 2, 5), ("6 to 20", 6, 20), ("over 20", 21, 9999))} for k in E.NAMES} for w, s_ in (("buy", 1), ("short", -1))}
    say("age")
    C = many(Path(quant).parent / "phase41/conditions", ["ticker", "date", "market", "dollars", "swings", "size", "report"], L.FIRST)
    C = p[["ticker", "date"]].merge(C, on=["ticker", "date"], how="left", validate="one_to_one")
    from barstore.intel import matrix as MX
    groups = {g: [(n, (C[g] == i).to_numpy()) for i, n in enumerate(MX.AXES[g][1])] for g in ("market", "dollars", "swings", "size", "report") if g in MX.AXES} | {"sector": [(n, (p["sector"] == n).to_numpy()) for n in sorted(set(p["sector"].dropna())) if n not in ("", "Unknown")]}
    r["groups"] = {}
    for k in (*E.NAMES, "average", "logit", "drift"):
        top = {s_: D.best(s_ * S[k], np.isfinite(S[k]), 20) for s_ in (1, -1)}
        r["groups"][k] = [{"group": g, "value": n, "skill": {q: x for q, x in Y.skill(D, S[k], ex, h, fifth & m).items() if q in ("early", "late")}, "buy": made(top[1] & m, 1), "short": made(top[-1] & m, -1)} for g, v in groups.items() for n, m in v]
    dump(Path(out) / f"judge_{h}.json", r)
    say(h, {k: [round(100 * (r["skill"][k][q] or {}).get("mean", 0), 2) for q in ("early", "late")] for k in main})
elif what == "waves":
    root, targets, quant, out, h = *rest[:4], int(rest[4])
    from barstore.intel import answers as A
    cat = B.WAVE[h]
    life = [f"{cat}_{u}_{a}" for u in ("up", "dn") for a in ("stage", "points", "compression", "relative", "pressure")]
    p = many(Path(quant) / "factors", ["sid", "ticker", "date", "sector", "session", "half", "high"], L.FIRST)
    e = many(Path(out) / "engines", ["sid", "date", *[f"{k}_{a}" for k in E.NAMES for a in ("dir", "cover", "run", "gain")], f"{cat}_up_state", f"{cat}_dn_state"], L.FIRST)
    s, q = pd.read_parquet(Path(quant) / f"wave_scores_{h}.parquet"), pd.read_parquet(Path(quant) / f"steps_{h}.parquet")
    plan = pd.read_parquet(Path(out) / f"plans_{h}.parquet")
    facts_ = ["dollars", "vol_21", "si", "tight", "v_1", "v_5", "hi_252", "r_21", "r_63", "r_126", "m_spy_200", "m_vol", "i_above50", "e_age"]
    z = results(root, h, L.FIRST, facts_, ("ret", "avg", "mfe", "mae", "mkt", "sec"))
    for x in (e, s, q, plan, z):
        same(p, x)
    T_ = many(Path(targets) / "targets", ["sid", "date", f"up_{h}", f"dn_{h}", f"when_{h}"], L.FIRST)
    T_ = p[["sid", "date"]].merge(T_, on=["sid", "date"], how="left", validate="one_to_one")
    names, D = p["date"].to_numpy(str), Y.Days(p["date"].to_numpy(str))
    ret, ex = z["ret"].to_numpy(float), z["ex"].to_numpy(float)
    fin = np.isfinite(ret)
    mfe, mae = np.where(fin, z[f"mfe_{h}"], np.nan), np.where(fin, z[f"mae_{h}"], np.nan)
    size, unit = A.SIZES[h], z["vol_21"].to_numpy(float) * h ** .5
    everyone = np.ones(len(p), bool)
    score_place = lambda v, m: D.rank(v, m) / np.bincount(D.code[m], minlength=D.n)[D.code]
    average = U.average(e)
    r = {"h": h, "type": B.TYPES[h], "category": cat, "sides": {}}
    say("tables")
    for side, w in ((1, "buy"), (-1, "short")):
        u = "up" if side > 0 else "dn"
        with_, against = (T_[f"up_{h}"], T_[f"dn_{h}"]) if side > 0 else (T_[f"dn_{h}"], T_[f"up_{h}"])
        with_, against = np.where(fin, with_, np.nan), np.where(fin, against, np.nan)
        best, worst = (mfe, mae) if side > 0 else (-mae, -mfe)                                     # the furthest it went with and against the trade
        # z[mkt], z[sec]: the stock minus the market, minus its sector, at the end of the time
        ahead_m, ahead_s = side * z[f"mkt_{h}"].to_numpy(float), side * z[f"sec_{h}"].to_numpy(float)
        yes = lambda x, v: np.where(np.isfinite(v), x, np.nan).astype(float)
        large = {"main": with_, "absolute": yes(best >= size, best), "beyond the market": yes(ahead_m >= .75 * size, ahead_m), "beyond the sector": yes(ahead_s >= .75 * size, ahead_s), "in own swings": yes(best >= 2 * unit, best)}
        lean = side * (s["up"] - s["dn"]).to_numpy(float)
        fit = q[w].to_numpy(bool)
        both = np.where(fit, score_place(lean, fit) + score_place(side * average, fit), np.nan)
        engine_only = np.where(fit, side * average, np.nan)
        cost = Y.cost(z, h, side)
        orders = {"early waves": (lean, fit), "early waves with engines": (both, fit), "engines alone": (engine_only, fit), "half-year strength": (side * p["half"].to_numpy(float), everyone), "near its one-year high": (side * p["high"].to_numpy(float), everyone),
                  "daily swings": (z["vol_21"].to_numpy(float), everyone), "chance": (np.random.default_rng(h).random(len(p)), everyone)}
        o = {"lists": {}, "definitions": {}, "base": {k: {pp: round(float(np.nanmean(v[D.row[pp]])), 4) for pp in ("early", "late")} for k, v in large.items()}}
        masks = {}
        for name, (v, m) in orders.items():
            o["lists"][name] = {}
            for n in QW.LISTS:
                x = QW.lists(D, v, m, with_, against, n)
                mask = x.pop("mask")
                if n == 20:
                    masks[name] = mask
                    for pp in ("early", "late"):
                        k = mask & D.row[pp] & fin
                        pr, pm = plan[f"{w}_ret"].to_numpy(float)[k], plan[f"{w}_how"].to_numpy()[k]
                        filled = np.isfinite(pr)
                        x[pp] |= {"net": Y.sure(side * ret[k] - cost[k], names[k], h), "ex": Y.sure(side * ex[k] - cost[k], names[k], h), "plan": Y.sure(pr[filled] - cost[k][filled], names[k][filled], h), "target_first": round(float((pm[filled] == P.REACHED).mean()), 4),
                                  "stopped": round(float((pm[filled] == P.STOPPED).mean()), 4), "best": round(float(np.nanmedian(best[k])), 4), "worst": round(float(np.nanmedian(worst[k])), 4), "false": round(float(np.nanmean(with_[k] == 0)), 4)}
                o["lists"][name][n] = x
            o["definitions"][name] = {k: {pp: round(float(np.nanmean(v_[masks[name] & D.row[pp]])), 4) for pp in ("early", "late")} for k, v_ in large.items()}
        o["engines_add"] = QW.better(D, masks["early waves with engines"], masks["early waves"], with_, h)
        say(w, "lists")
        st = e[f"{cat}_{u}_state"].to_numpy()
        o["states"] = {}
        for i, name in enumerate(B.STATES):
            o["states"][name] = {}
            for pp in ("early", "late"):
                k = (st == i) & D.row[pp] & np.isfinite(with_)
                o["states"][name][pp] = {"n": int(k.sum()), "large_with": round(float(with_[k].mean()), 4), "large_against": round(float(against[k].mean()), 4), "best": round(float(np.nanmedian(best[k])), 4), "worst": round(float(np.nanmedian(worst[k])), 4),
                                         "ahead": round(float((side * ex[k] > 0).mean()), 4), "ex": Y.sure((side * ex[k] - cost[k]), names[k], h), "plan_target": round(float((plan[f"{w}_how"].to_numpy()[k] == P.REACHED).mean()), 4), "plan_stop": round(float((plan[f"{w}_how"].to_numpy()[k] == P.STOPPED).mean()), 4)}
        # four groups that looked the same at the start of a wave, against others of the same day, swings and dollars
        first = np.isin(st, (1, 2))
        lit = st == 2
        half_way = best >= .5 * size
        groups = {"became a large move": first & (with_ > 0), "formed, went nowhere": (st == 1) & (with_ == 0) & ~half_way & np.isfinite(best), "false breakout": lit & (with_ == 0) & (worst <= -.5 * size), "went the wrong way": first & (against > 0) & (with_ == 0)}
        cell = pd.Series(names) + "_" + pd.Series(score_place(z["vol_21"].fillna(0).to_numpy(float), everyone) * 4.999 // 1).astype(int).astype(str) + "_" + pd.Series(score_place(z["dollars"].fillna(0).to_numpy(float), everyone) * 2.999 // 1).astype(int).astype(str)
        code = pd.factorize(cell)[0]
        looks = {**{f"{k}_dir": side * e[f"{k}_dir"].to_numpy(float) for k in E.NAMES}, "average": side * average, **{k: z[k].to_numpy(float) for k in ("tight", "v_1", "v_5", "r_21", "r_126", "hi_252", "e_age", "i_above50")}, "potential": s["move"].to_numpy(float)}
        o["alike"] = {"rows": {k: int(m.sum()) for k, m in groups.items()}, "facts": {}}
        for f_, v in looks.items():
            v = np.nan_to_num(D.rank(v, np.isfinite(v)) / np.maximum(np.bincount(D.code[np.isfinite(v)], minlength=D.n), 1)[D.code])
            mean = (np.bincount(code, v) / np.bincount(code))[code]
            o["alike"]["facts"][f_] = {k: {pp: round(float(100 * (v - mean)[m & D.row[pp]].mean()), 1) for pp in ("early", "late") if (m & D.row[pp]).any()} for k, m in groups.items()}
        # the surroundings in which waves come
        o["world"] = {}
        for name, m in (("market above its 200-day average", z["m_spy_200"] > 0), ("market below it", z["m_spy_200"] <= 0), ("calm market", z["m_vol"] <= .01), ("wild market", z["m_vol"] > .01), ("most of the industry rising", z["i_above50"] >= .6), ("most of the industry falling", z["i_above50"] <= .4)):
            m = m.to_numpy(bool)
            o["world"][name] = {pp: {"n": int((g := masks["early waves"] & m & D.row[pp]).sum()), "right": round(float(np.nanmean(with_[g])), 4) if g.sum() > 99 else None, "usual": round(float(np.nanmean(with_[m & D.row[pp]])), 4), "net": Y.sure(side * ret[g & fin] - cost[g & fin], names[g & fin], h) if g.sum() > 99 else None} for pp in ("early", "late")}
        r["sides"][w] = o
        say(h, w, {k: [(o["lists"][k][20][pp]["right"], round(100 * (o["lists"][k][20][pp]["net"] or {}).get("mean", 0), 2)) for pp in ("early", "late")] for k in orders}, o["engines_add"])
    dump(Path(out) / f"waves_{h}.json", r)
elif what in ("board", "claims"):
    root, quant, out = rest
    p = many(Path(quant) / "factors", ["sid", "ticker", "date", "session", "momentum", "residual", "drift"], L.FIRST)
    names = p["date"].to_numpy(str)
    D = Y.Days(names)

    def sides_made(h, side, z, plan, m, more=True):
        """What the rows of m made: with the plan, held to the end, and against the average stock; after costs."""
        ret, ex = z["ret"].to_numpy(float), z["ex"].to_numpy(float)
        cost, w = Y.cost(z, h, side), "buy" if side > 0 else "short"
        out_ = {k: {} for k in ("plan", "held", "ex", "more")}
        for q in ("early", "late"):
            k = m & D.row[q] & np.isfinite(ret)
            net, lead = side * ret[k] - cost[k], side * ex[k] - cost[k]
            pr, how = plan[f"{w}_ret"].to_numpy(float)[k], plan[f"{w}_how"].to_numpy()[k]
            f = np.isfinite(pr)
            got = pr[f] - cost[k][f]
            for a, v, d in (("plan", got, names[k][f]), ("held", net, names[k]), ("ex", lead, names[k])):
                b_ = Y.sure(v, d, h) if len(v) >= 50 else None
                out_[a][q] = {"n": len(v), "net": round(float(v.mean()), 5) if len(v) else None, "low": b_ and b_["low"], "high": b_ and b_["high"], "p": b_ and b_["p"]}
            gain, loss = got[got > 0].sum(), -got[got < 0].sum()
            best, worst = (z["mfe"], z["mae"]) if side > 0 else (-z["mae"], -z["mfe"])
            out_["more"][q] = {"days": int(len(np.unique(names[k]))), "won": round(float((got > 0).mean()), 4), "right": round(float((lead > 0).mean()), 4), "factor": round(float(gain / loss), 2) if loss > 0 else None, "target": round(float((how[f] == P.REACHED).mean()), 4),
                               "stop": round(float((how[f] == P.STOPPED).mean()), 4), "time": round(float((how[f] == P.TIME).mean()), 4), "best": round(float(np.nanmedian(best.to_numpy(float)[k])), 4), "worst": round(float(np.nanmedian(worst.to_numpy(float)[k])), 4),
                               "low_10": round(float(np.quantile(got, .1)), 4), "high_90": round(float(np.quantile(got, .9)), 4)} if f.any() else None
        return out_
    if what == "board":
        e = many(Path(out) / "engines", ["sid", "date", *[f"{k}_{a}" for k in E.NAMES for a in ("dir", "move", "cover", "gain")]], L.FIRST)
        f = pd.concat([store.read(root, features=[*B.NEEDS, "dollars", "vol_21", "si"], first=y, last=y).sort_values(["date", "sid"], kind="stable") for y in store.years(root) if y >= L.FIRST], ignore_index=True)
        life = pd.concat([pd.read_parquet(g, columns=["sid", "date", *B.LIFE]) for g in years(Path(root) / "lifecycle", L.FIRST)], ignore_index=True)
        life = p[["sid", "date"]].merge(life, on=["sid", "date"], how="left", validate="one_to_one")
        for x in (e, f, life):
            same(p, x)
        say("tables")
        base = pd.concat([p[["momentum", "residual"]], e.drop(columns=["sid", "date"]), f[list(B.NEEDS)], life[list(B.LIFE)]], axis=1)
        sid, session = pd.factorize(p["sid"])[0], p["session"].to_numpy()
        o = np.lexsort((session, sid))[::-1]                                                 # the next report of each stock, from its end backwards
        hit = pd.Series(np.where(f["e_age"].to_numpy()[o] == 0, session[o], np.nan))
        nxt = hit.groupby(sid[o]).transform(lambda x: x.ffill().shift(1)).to_numpy()
        report = np.full(len(p), np.nan)
        report[o] = nxt - session[o]
        say("reports")
        res, fits = {}, {s: B.candidate(base, s) & ~(np.asarray(report, float) <= B.SOON) for s in (1, -1)}      # the rule of phase 6 as it was, with the dates of reports nobody knew before (phase 6.1)
        for h in HOLDS:
            move = pd.read_parquet(Path(quant) / f"wave_scores_{h}.parquet", columns=["sid", "date", "move"])
            plan, z = pd.read_parquet(Path(out) / f"plans_{h}.parquet"), results(root, h, L.FIRST, cols=("ret", "avg", "mfe", "mae")).rename(columns={f"mfe_{h}": "mfe", f"mae_{h}": "mae"})
            for x in (move, plan, z):
                same(p, x)
            base["large"] = QW.place(move["move"].to_numpy(float), D.code)
            for s, w in ((1, "buy"), (-1, "short")):
                on = B.kinds(base, s, D.code)
                res[f"any|{w}|{h}"] = {"all": sides_made(h, s, z, plan, np.ones(len(p), bool)), "fits": sides_made(h, s, z, plan, fits[s])}
                for k, v in on.items():
                    if h in v:
                        res[f"{k}|{w}|{h}"] = {"all": sides_made(h, s, z, plan, v[h]), "fits": sides_made(h, s, z, plan, v[h] & fits[s])}
            say(h)
        mine = [k for k in res if not k.startswith("any")]
        for a in ("plan", "held", "ex"):
            chance = [max((res[k]["fits"][a][q]["p"] if res[k]["fits"][a][q]["p"] is not None else 1.0) for q in ("early", "late")) for k in mine]
            for k, c in zip(mine, V.holm(chance)):
                lows = [res[k]["fits"][a][q]["low"] for q in ("early", "late")]
                res[k].setdefault("holds", {})[a] = bool(all(x is not None and x > 0 for x in lows) and c < .05)
        for k in mine:
            res[k]["proven"] = res[k]["holds"]["plan"] or res[k]["holds"]["held"]
            x = res[k]["fits"]
            print(f"{k:22s} n {x['held']['early']['n']:6d} {x['held']['late']['n']:6d} | plan {100 * (x['plan']['early']['net'] or 0):+.2f} {100 * (x['plan']['late']['net'] or 0):+.2f} | held {100 * (x['held']['early']['net'] or 0):+.2f} {100 * (x['held']['late']['net'] or 0):+.2f} | against average {100 * (x['ex']['early']['net'] or 0):+.2f} {100 * (x['ex']['late']['net'] or 0):+.2f} | {res[k]['holds']} paid {B.paid(x)}")
        dump(Path(out) / "board.json", res)
    else:
        J = {h: json.loads((Path(out) / f"judge_{h}.json").read_text()) for h in HOLDS}
        WV = json.loads((Path(out) / "waves_21.json").read_text())
        rows = [(1, "Strength turning orders stocks over 21 sessions", J[21]["skill"]["turn"]), (2, "Compression and expansion orders them over 10", J[10]["skill"]["squeeze"]), (3, "Catalyst repricing orders them over 10", J[10]["skill"]["catalyst"]),
                (4, "Sector and leadership orders them over 42", J[42]["skill"]["leader"]), (5, "The plain average of the four orders them over 21", J[21]["skill"]["average"]), (6, "The engines improve the learned order of the 15 factors over 21", J[21]["gain"]["engines on top of the factors"])]
        e = many(Path(out) / "engines", ["sid", "date", *[f"{k}_dir" for k in E.NAMES]], L.FIRST)
        same(p, e)
        up, dn = U.sides(e)
        C = many(Path(quant).parent / "phase41/conditions", ["ticker", "date", "market", "age", "dollars"], L.FIRST)
        C = p[["ticker", "date"]].merge(C, on=["ticker", "date"], how="left", validate="one_to_one")
        from barstore.intel import matrix as MX
        bull = (C["market"] == [str(x).lower() for x in MX.AXES["market"][1]].index("bullish")).to_numpy()

        def ahead(h, side, m):
            z = results(root, h, L.FIRST)
            same(p, z)
            ex, c = z["ex"].to_numpy(float), Y.cost(z, h, side)
            return {q: Y.sure((side * ex - c)[k], names[k], h) for q in ("early", "late") for k in [m(z) & D.row[q] & np.isfinite(ex)]}
        best = lambda v, ok: D.best(v, np.isfinite(v) & ok, 20)
        every = np.ones(len(p), bool)
        logit = pd.read_parquet(Path(quant) / "scores_5.parquet", columns=["logit"])["logit"].to_numpy(float)
        age = many(Path(root) / "features", ["sid", "date", "e_age"], L.FIRST)
        age = p[["sid", "date"]].merge(age, on=["sid", "date"], how="left", validate="one_to_one")["e_age"].to_numpy(float)
        say("tables")
        rows += [(7, "Buys with three engines or more for and none against beat the average stock over 21", ahead(21, 1, lambda z: (up >= 3) & (dn == 0))), (8, "Shorts with three engines or more for and none against do", ahead(21, -1, lambda z: (dn >= 3) & (up == 0)))]
        nine = {w: WV["sides"][w]["engines_add"] for w in ("buy", "short")}
        rows += [(9, "Engines make the early-wave list of 20 more precise over 21", {q: min((nine[w][q] for w in nine), key=lambda x: x["low"]) for q in ("early", "late")} | {"sides": nine}),
                 (10, "Momentum buys in a bullish market beat the average stock over 63", ahead(63, 1, lambda z: best(p["momentum"].to_numpy(float), every) & bull)), (11, "Earnings-drift buys within 10 sessions of a report do over 10", ahead(10, 1, lambda z: best(p["drift"].to_numpy(float), age <= 10))),
                 (12, "Buys of the five-day logistic model over $200M a day do over 5", ahead(5, 1, lambda z: best(logit, z["dollars"].to_numpy(float) > 200e6)))]
        chance = V.holm([max(r["early"]["p"], r["late"]["p"]) for _, _, r in rows])
        res = [{"n": n, "text": t, "early": r["early"], "late": r["late"], "chance": round(c, 4), "holds": bool(r["early"]["low"] > 0 and r["late"]["low"] > 0 and c < .05), **({"sides": r["sides"]} if "sides" in r else {})} for (n, t, r), c in zip(rows, chance)]
        for r in res:
            print(r["n"], r["text"], r["early"], r["late"], r["chance"], "HOLDS" if r["holds"] else "no")
        dump(Path(out) / "claims.json", res)
say("done")
