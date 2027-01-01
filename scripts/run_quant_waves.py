"""Phase 5, part C: early waves (barstore/quant/waves.py). No calls.
  run_quant_waves.py rank DATABASE TARGETS OUT H         the ranker, learned year by year -> OUT/wave_scores_H.parquet, OUT/wave_weights_H.json
  run_quant_waves.py judge TESTSET DATABASE TARGETS OUT H   precision and recall of every step and of its rivals, and what the lists did with the waves that came -> OUT/waves_H.json"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.intel import answers as A, lifecycle as W, research as R  # noqa: E402
from barstore.opportunity import store  # noqa: E402
from barstore.quant import model as L, study as Y, waves as Q  # noqa: E402

t0, what, rest = time.time(), sys.argv[1], sys.argv[2:]
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
LIFE = sorted({*Q.LIFE, *A.EXTRA})


def table(root, targets, h, features, outcomes=(), first=0):
    parts = []
    for y in store.years(root):
        if y < first:
            continue
        z = store.read(root, features=list(dict.fromkeys(features)), outcomes=[f"state_{h}", *outcomes], first=y, last=y)
        z = z.merge(pd.read_parquet(f"{root}/lifecycle/{y}.parquet", columns=["sid", "date", *LIFE]), on=["sid", "date"], validate="one_to_one")
        t = pd.read_parquet(f"{targets}/targets/{y}.parquet", columns=["sid", "date", f"up_{h}", f"dn_{h}"]).rename(columns={f"up_{h}": "up", f"dn_{h}": "dn"})
        z = z.merge(t, on=["sid", "date"], validate="one_to_one").sort_values(["date", "sid"], kind="stable")
        z.loc[~store.usable(z[f"state_{h}"]), ["up", "dn"]] = np.nan
        parts.append(z.astype({c: "float32" for c in z.columns if z[c].dtype == "float64"}).drop(columns=["industry", f"state_{h}"]))
    return pd.concat(parts, ignore_index=True)


if what == "rank":
    root, targets, out, h = rest[0], rest[1], rest[2], int(rest[3])
    z = table(root, targets, h, A.P.USED)
    days = np.unique(z["date"].to_numpy(str))
    session, year = np.searchsorted(days, z["date"].to_numpy(str)), z["date"].str[:4].astype(int).to_numpy()
    X = A.design(z)
    say("facts", X.shape)
    res, w = {}, {}
    for k, y in (("up", z["up"]), ("dn", z["dn"]), ("move", np.fmax(z["up"], z["dn"]))):
        res[k], ww = L.forward(X, y.to_numpy(float), session, year, h, True)
        w[k] = {str(a): [round(float(v), 6) for v in b] for a, b in ww.items()}
        say(k)
    pd.concat([z[["sid", "date"]], pd.DataFrame(res)], axis=1)[year >= L.FIRST].to_parquet(Path(out) / f"wave_scores_{h}.parquet", index=False)
    (Path(out) / f"wave_weights_{h}.json").write_text(json.dumps({"inputs": A.USED, "models": w}))
else:
    src, root, targets, out, h = rest[0], rest[1], rest[2], rest[3], int(rest[4])
    touch = [f"up_{Q.TARGET[h]}", f"dn_{Q.TARGET[h]}", f"up_{Q.AGAINST}", f"dn_{Q.AGAINST}"]
    z = table(root, targets, h, ["d_20", "vol_21", "r_126", "hi_252", "lo_252", "own_63", "dollars", "si"], [*touch, f"ret_{h}", f"avg_{h}"], L.FIRST)
    s = pd.read_parquet(Path(out) / f"wave_scores_{h}.parquet")
    if not (s["sid"].equals(z["sid"]) and s["date"].equals(z["date"])):
        raise SystemExit("tables are not in the same order")
    from barstore.system.detectors import Data
    P = Data(src, start="2016-01-01")
    b = W.base(P.c, P.spy)
    at, name = pd.Index(P.I).get_indexer(z["date"]), pd.Index(P.cols).get_indexer(z["ticker"])
    hi, lo, C = P.c.rolling(20).max().to_numpy("float32"), P.c.rolling(20).min().to_numpy("float32"), P.c.to_numpy("float32")
    z["r20"] = ((C == hi).astype("int8") - (C == lo).astype("int8"))[at, name]
    say("prices")
    D, sid = Y.Days(z["date"].to_numpy(str)), pd.factorize(z["sid"])[0]
    session = at
    every = np.ones(len(z), bool)
    potential = (D.rank(s["move"].to_numpy(float), every) / np.bincount(D.code)[D.code] + .5)
    doubted, lost_at = (P.doubted if P.doubted is not None else np.zeros((P.T + 1, P.N), "int32")), A.unproven(P)
    own, sd, O, H_, L_ = b["own"].to_numpy("float32"), b["sd"].to_numpy("float32"), P.o.to_numpy("float32"), P.h.to_numpy("float32"), P.l.to_numpy("float32")
    res, chance = {"h": h, "sides": {}}, np.random.default_rng(h).random(len(z))
    for side, word in ((1, "buy"), (-1, "short")):
        with_, against = (z["up"], z["dn"]) if side > 0 else (z["dn"], z["up"])
        with_, against = with_.to_numpy(float), against.to_numpy(float)
        rank = side * (s["up"] - s["dn"]).to_numpy(float)
        only = (s["up"] if side > 0 else s["dn"]).to_numpy(float)
        e = Q.steps(z, side, sid, session, potential)
        kept = z[["sid", "date"]].copy() if side > 0 else kept
        kept[word] = e["qualification"]
        rivals = {"126-day return": side * z["r_126"].to_numpy(float), "closeness to the one-year high" if side > 0 else "closeness to the one-year low": (z["hi_252"] if side > 0 else -z["lo_252"]).to_numpy(float), "63 days against its industry": side * z["own_63"].to_numpy(float),
                  "daily swings": z["vol_21"].to_numpy(float), "chance": chance}
        ways = {"everybody, by our ranking": (rank, every), "found": (rank, e["discovery"]), "found and qualified": (rank, e["qualification"]), "found, qualified and ready": (rank, e["readiness"]), "everybody, by the chance of this move alone": (only, every),
                "found and qualified, by the chance of this move alone": (only, e["qualification"]), "found and qualified, any order": (chance, e["qualification"])} | {k: (v, every) for k, v in rivals.items()}
        r, masks = {"steps": {}, "lists": {}, "against_rivals": {}}, {}
        day = z["date"].to_numpy(str)
        for k, m in {"everybody": every, **e}.items():
            r["steps"][k] = {p: {"a_day": round(float((m & (day >= a) & (day <= b_)).sum() / len(np.unique(day[(day >= a) & (day <= b_)]))), 1), "right": round(float(np.nanmean(with_[m & (day >= a) & (day <= b_)])), 5), "wrong_way": round(float(np.nanmean(against[m & (day >= a) & (day <= b_)])), 5),
                                 "recall": round(float(np.nansum(with_[m & (day >= a) & (day <= b_)]) / max(np.nansum(with_[(day >= a) & (day <= b_)]), 1)), 4)} for p, a, b_ in Y.PERIODS}
        target, ret, ex = Q.first_to(z, side, h), z[f"ret_{h}"].to_numpy(float), z[f"avg_{h}"].to_numpy(float)
        target = np.where(np.isfinite(ret), target, np.nan)
        cost = Y.cost(z, h, side)
        for k, (v, m) in ways.items():
            r["lists"][k] = {}
            for n in Q.LISTS:
                x = Q.lists(D, v, m, with_, against, n)
                mask = x.pop("mask")
                if n == 20:
                    masks[k] = mask
                    for p, a, b_ in Y.PERIODS:
                        q = mask & np.isfinite(ret) & (day >= a) & (day <= b_)
                        x[p] |= {"target_first": round(float(target[q].mean()), 4), "net": Y.sure(side * ret[q] - cost[q], day[q], h), "ex": Y.sure(side * ex[q] - cost[q], day[q], h), "right_range": Y.sure(with_[mask & np.isfinite(with_) & (day >= a) & (day <= b_)], day[mask & np.isfinite(with_) & (day >= a) & (day <= b_)], h)}
                r["lists"][k][n] = x
        say(word, "lists")
        mine = "found and qualified"
        plain = [k for k in rivals if k not in ("chance", "daily swings")]
        for k in rivals:
            r["against_rivals"][k] = Q.better(D, masks[mine], masks[k], with_, h)
        r["best_rival"] = {p: max(plain, key=lambda k: r["lists"][k][20][p]["right"]) for p in ("early", "late")}
        # the waves that came, with hindsight: how early were they on a list of 20 or 100, and how much was left
        c, o = C.astype(float) ** side, side * own
        ok = np.zeros(C.shape, bool)
        ok[at, name] = True
        W_ = [(j, a, p) for j in range(P.N) if ok[:, j].any() for a, p in R.waves_of(c[:, j], o[:, j], sd[:, j], h) if ok[a, j]]
        W_ = pd.DataFrame(W_, columns=["j", "a", "p"])
        fit = (W_["a"] < P.T - h) & (doubted[np.minimum(W_["a"] + h + 1, P.T), W_["j"]] == doubted[W_["a"] + 1, W_["j"]]) & (np.minimum(W_["a"] + h, P.T - 1) <= lost_at[W_["j"]])
        W_ = W_[fit].reset_index(drop=True)
        big, cut = {}, np.searchsorted(P.I, "2021-01-01")
        for k in (mine, "found, qualified and ready", *rivals):
            for n in (20, 100):
                m = masks[k] if n == 20 else Q.lists(D, *ways[k], with_, against, 100)["mask"]
                on = np.zeros(C.shape, bool)
                on[at[m], name[m]] = True
                nxt = np.full((P.T + 1, P.N), P.T, "int32")
                for i in range(P.T - 1, -1, -1):
                    nxt[i] = np.where(on[i], i, nxt[i + 1])
                when = nxt[W_["a"], W_["j"]]
                seen = when < W_["p"].to_numpy()
                q = W_[seen].assign(at=when[seen])
                jj, a, p, d = (q[x].to_numpy() for x in ("j", "a", "p", "at"))
                e0 = O[d + 1, jj] ** float(side)
                left = np.clip((c[p, jj] / e0 - 1) / (c[p, jj] / c[a, jj] - 1), -1, 1.5)
                worst = np.array([(np.nanmin(L_[u + 1: v + 1, x]) / O[u + 1, x] - 1) if side > 0 else -(np.nanmax(H_[u + 1: v + 1, x]) / O[u + 1, x] - 1) for u, v, x in zip(d, p, jj)])
                big.setdefault(k, {})[n] = {nm: {"waves": int(g.sum()), "never_listed": round(float(1 - seen[g].mean()), 4), "after": round(float(np.median((d - a)[g[seen]])), 1), "left": round(float(np.nanmedian(left[g[seen]])), 3), "worst": round(float(np.nanmedian(worst[g[seen]])), 4)}
                                        for nm, g in (("early", (W_["a"] < cut).to_numpy()), ("late", (W_["a"] >= cut).to_numpy())) if seen[g].sum() >= 20}
        r["waves"] = big
        res["sides"][word] = r
        say(word, {k: {p: (r["lists"][k][20][p]["right"], r["lists"][k][20][p]["way"]) for p in ("early", "late")} for k in ("found and qualified", *rivals)})
    kept.to_parquet(Path(out) / f"steps_{h}.parquet", index=False)
    Path(out, f"waves_{h}.json").write_text(json.dumps(res, allow_nan=False))
say("done")
