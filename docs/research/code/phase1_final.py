"""Phase 1, final form: the 40 baseline rules traded by the shared engine, with every trade kept.
  python phase1_final.py run OUT PART VARIANT [DATA]    PART: batch_price, batch_monthly, batch_events+batch_flows
                                                       VARIANT: base; close (bought at the next close instead of the next open); known (only statements with a real filing day); or a name for another DATA folder
  python phase1_final.py coverage OUT                  what share of the data each strategy needs is there, by period
  python phase1_final.py table OUT                     evidence, labels, sensitivities -> src/barstore/system/results.json"""
import sys, os, json, glob, time, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore"); sys.path.insert(0, os.environ.get("ENGINE_SRC", "src")); t0 = time.time()
from barstore.system import detectors as X, measure as Y, coverage as C; from barstore.lab import evidence as V, experiments as L
mode, out = sys.argv[1], sys.argv[2]
KEEP = ["n", "side", "name", "ticker", "d", "entry", "exit", "days", "hold", "state", "how", "gross", "cost", "r", "ex", "spy", "counted"]
if mode == "run":
    part, variant = sys.argv[3].split("+"), sys.argv[4]; data = sys.argv[5] if len(sys.argv) > 5 else "data/testset"
    D = X.Data(data, known_dates_only=variant == "known"); z = pd.concat([Y.traded(D, s, entry="close" if variant == "close" else "open")[KEEP] for s in X.signals(D, part) if not s.world])
    z.to_parquet(f"{out}/{variant}_{part[0]}.parquet", index=False); print(variant, part, len(z), "trades;", z.how.value_counts().to_dict(), round(time.time() - t0), "s")
elif mode == "coverage":
    D = X.Data("data/testset", start="2002-01-01"); rows = C.report(D); json.dump(rows, open(f"{out}/coverage.json", "w")); T = pd.DataFrame(rows)
    pd.set_option("display.width", 200); print(T.assign(v=T["all"].map("{:.0%}".format) + " / " + T.dead.map("{:.0%}".format) + " " + T.use).pivot(index="n", columns="period", values="v")[[p[0] for p in C.PERIODS]].to_string(), round(time.time() - t0), "s")
else:
    get = lambda v: pd.concat([pd.read_parquet(f) for f in glob.glob(f"{out}/{v}_batch_*.parquet")]); base = get("base"); cov = json.load(open(f"{out}/coverage.json")); tried = L.tried([x for x in L.read() if x["family"] == "strategies"]); rows = []
    firsts = {n: C.since(cov, n) or "2014" for n in C.NEEDS}; others = {v: get(v).query("counted").loc[lambda x: x.d >= x.n.map(firsts)].groupby(["n", "side"]).ex.mean() for v in ("close", "known", "lost0", "lost70") if glob.glob(f"{out}/{v}_batch_*.parquet")}
    for (n, side), a in base.groupby(["n", "side"]):
        first = C.since(cov, int(n)); z = a[a.counted & (a.d >= (first or "2014"))]; cut = Y.CUT if (first or "2014") < "2018" else "2022-07-01"; hold = z.days.mean(); e, m, g = (V.bootstrap(z[k], z.d, hold) for k in ("ex", "r", "gross")); w = z.r > 0; h = [z.ex[z.d < cut].mean(), z.ex[z.d >= cut].mean()]
        rows.append({"n": int(n), "side": side, "name": z.name.iloc[0], "trades": len(z), "open": int((a.state == "open").sum()), "recent": int((~a.counted & (a.state == "closed")).sum()), "gone": int(z.how.eq("stopped trading").sum()), "late_sale": int(z.how.eq("late").sum()), "dead": int(z.ticker.str.endswith("~").sum()),
                     "e": e, "m": m, "gross": z.gross.mean(), "cost": z.cost.mean(), "win": w.mean(), "worst": z.r.min(), "halves": h, "half_cost": (z.ex + z.cost / 2).mean(), "double_cost": (z.ex - z.cost).mean(), "walk": V.walk_forward(z, int(first or 2014) + 3), "since": first, "cut": cut[:4], "spy": z.spy.mean(), **{"with_" + v: float(o.get((n, side), np.nan)) for v, o in others.items()}})
    hol = V.holm([r["e"]["p"] if r["e"] else 1.0 for r in rows], tried); f = lambda v, k=100, d=2: None if v is None or not np.isfinite(v) else round(float(v) * k, d); T = []
    for r, q in zip(rows, hol):
        e, m, use, w = r["e"], r["m"], r["since"], r["walk"]; g = V.judge(e, q, *r["halves"], r["double_cost"], w["ex"], use is not None)
        T.append({"n": r["n"], "name": r["name"], "side": r["side"], "grade": g, "since": use, "cut": r["cut"], "trades": r["trades"], "open": r["open"], "recent": r["recent"], "gone": r["gone"], "late_sale": r["late_sale"], "dead": r["dead"], "gross": f(r["gross"]), "cost": f(r["cost"]), "net": f(m["mean"]), "net_low": f(m["low"]), "net_high": f(m["high"]), "win": f(r["win"]), "worst": f(r["worst"]), "spy": f(r["spy"]),
                  "ex": f(e["mean"]), "low": f(e["low"]), "high": f(e["high"]), "t": f(e["mean"] / e["se"], 1), "p": f(e["p"], 1, 4), "p_all": f(q, 1, 3), "early": f(r["halves"][0]), "late": f(r["halves"][1]), "half_cost": f(r["half_cost"]), "double_cost": f(r["double_cost"]), "walk": {"years": w["years"], "right": w["right"], "ex": f(w["ex"]), "net": f(w["net"])},
                  "need": f(V.seen(e["se"])), "need_all": f(V.seen(e["se"], tried)), "power": f(V.power(V.WORTH, e["se"]), 100, 0), **{k: f(v) for k, v in r.items() if k.startswith("with_")}})
    T.sort(key=lambda x: (["under validation", "promising", "inconclusive", "rejected", "restricted", "few"].index(x["grade"]), -(x["t"] or -9)))
    pd.set_option("display.width", 330, "display.max_columns", 60, "display.max_rows", 99); D = pd.DataFrame(T); print(D.drop(columns=["walk", "spy", "gross", "need_all"]).assign(name=D.name.str[:22], walk=D.walk.map(lambda w: f"{w['right']}/{w['years']} {w['ex']}")).to_string()); print(D.grade.value_counts().to_dict(), "tried", tried, "net>0:", int((D.net > 0).sum()))
    p = os.path.join(os.path.dirname(X.__file__), "results.json"); J = json.load(open(p)); J["before_review"] = J.get("before_review") or J["traded"]; J["traded"], J["coverage"], J["tried"], J["labels"], J["tested"] = T, cov, tried, V.LABELS, base.d.max(); json.dump(J, open(p, "w"), separators=(",", ":"))
