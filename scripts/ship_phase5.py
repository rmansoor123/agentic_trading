"""Puts the results of Phase 5 where the pages and the nightly job read them. No calls; the only thing worked out here is the correction for eight hypotheses.
  ship_phase5.py OUT      -> src/barstore/quant/{models,study}.json"""
import json
import sys
from pathlib import Path

import pandas as pd

HOME = Path(__file__).resolve().parents[1] / "src/barstore"
sys.path.insert(0, str(HOME.parent))
from barstore.lab import evidence as E  # noqa: E402
from barstore.quant import factors as Q, study as Y, waves as V  # noqa: E402

out = Path(sys.argv[1])
read = lambda n: json.loads((out / n).read_text())
put = lambda p, x: p.write_text(json.dumps(x, allow_nan=False, separators=(",", ":")))
e = lambda x: None if not x else [x["mean"], x["low"], x["high"], x["p"]]
HOLDS, PAIR = (5, 10, 21, 42, 63), ("early", "late")
J = {h: read(f"judge_{h}.json") for h in HOLDS}
WV = {h: read(f"waves_{h}.json") for h in (21, 63)}
acc, lap = read("accounts.json"), read("overlap.json")

last = lambda h, k: read(f"weights_{h}.json")["models"][k]["next"]
put(HOME / "quant/models.json", {"learned": "2014 to the last finished holding time before 2027", "inputs": list(Q.INPUTS), "tide": list(Q.TIDE), "models": {str(h): {k: last(h, k) for k in ("ridge", "rose", "move", "worst")} for h in (5, 21, 63)},
                                 "waves": {str(h): {k: read(f"wave_weights_{h}.json")["models"][k]["next"] for k in ("up", "dn", "move")} for h in (21, 63)},
                                 "supported": {**{f"{k} {h}": {s: J[h]["supported"][k][s] for s in ("buy", "short")} for h in (5, 21, 63) for k in ("ridge", "equal")},
                                               **{f"wave {h}": {s: all((w["lists"]["found and qualified"]["20"][p]["net"] or {"low": -1})["low"] > 0 for p in PAIR) for s, w in WV[h]["sides"].items()} for h in (21, 63)}}})

# the eight hypotheses, corrected together on the later period; both periods must agree in sign
tests = [{"n": i + 1, "what": f"{v[0]} puts stocks in the right order over {v[2]} sessions", **{p: e(J[v[2]]["skill"][k][p]) for p in PAIR}} for i, (k, v) in enumerate(Q.FAMILIES.items())]
tests.append({"n": 6, "what": "Learned weights order better than a plain average over 21 sessions", **{p: e(J[21]["ridge_over_equal"][p]) for p in PAIR}})
worse = {}
for p in PAIR:                                                        # the weaker of the two sides, each against its best rival
    worse[p] = min((WV[21]["sides"][s]["against_rivals"][WV[21]["sides"][s]["best_rival"][p]] for s in ("buy", "short")), key=lambda x: x[p]["low"])[p]
tests.append({"n": 7, "what": "The early-wave list of 20 holds more right ones than the best plain rule, on both sides, over 21 sessions", **{p: e(worse[p]) for p in PAIR}})
both = {p: min((J[21]["picks"]["ridge"][s][p]["net"] for s in ("buy", "short")), key=lambda x: x["low"]) for p in PAIR}
tests.append({"n": 8, "what": "The best 20 as buys and the worst 20 as shorts make money after costs over 21 sessions", **{p: e(both[p]) for p in PAIR}})
for t, q in zip(tests, E.holm([t["late"][3] if t["late"][0] > 0 else 1.0 for t in tests])):
    t["q"], t["holds"] = round(float(q), 4), bool(q < .05 and t["late"][1] > 0 and t["early"][1] > 0)

scores = [{"h": h, "score": k, "skill": {p: e(r["skill"][k][p]) for p in PAIR}, "years": r["skill"][k]["years"], "steady": r["skill"][k]["steady"], "single": k in Q.FACTORS,
           **({"turnover": r["turnover"][k], "word": r["supported"][k]["word"], "picks": {s: {p: {a: (e(x[p][a]) if a in ("net", "ex", "before", "double", "hard") else x[p][a]) for a in x[p]} for p in PAIR} for s, x in r["picks"][k].items()},
               "tops": {n: {s: {p: [e(y["net"]), y["right"]] for p, y in z.items()} for s, z in x.items()} for n, x in r["tops"][k].items()}} if k in r["picks"] else {})} for h, r in J.items() for k in r["skill"]]
put(HOME / "quant/study.json", {
    "periods": {k: [a[:4], min(b[:4], "2026")] for k, a, b in Y.PERIODS}, "families": {k: {"name": v[0], "factors": [Q.NAMES[f] for f in v[1]], "main": v[2]} for k, v in Q.FAMILIES.items()}, "names": Q.NAMES, "hypotheses": tests, "scores": scores,
    "gain": {h: {p: e(r["ridge_over_equal"][p]) for p in PAIR} for h, r in J.items()}, "wait": {h: {k: {n: {"skill": {p: e(x["skill"][p]) for p in PAIR}, "net": {s: {p: e(y[p]) for p in PAIR} for s, y in x["net"].items()}} for n, x in v.items()} for k, v in r["wait"].items()} for h, r in J.items()},
    "groups": {h: {k: v for k, v in r["groups"].items()} for h, r in J.items() if h in (5, 21, 42, 63)},
    "answers": {h: {k: {"skill": {p: e(x) for p, x in v["skill"].items()}, "rival": {p: e(x) for p, x in v["rival"].items()} if "rival" in v else None, "calibration": v["calibration"]} for k, v in r["answers"].items()} for h, r in J.items()},
    "alike": lap["alike"], "adds": {h: {k: {p: e(x[p]) for p in PAIR} for k, x in v.items()} for h, v in lap["adds"].items()}, "without": {h: {k: {p: e(x[p]) for p in PAIR} for k, x in v.items()} for h, v in lap["without"].items()},
    "weights": {h: dict(zip([*Q.INPUTS], [round(x, 5) for x in read(f"weights_{h}.json")["models"]["ridge"]["next"][:-1]])) for h in HOLDS},
    "waves": {h: {"lists": list(V.LISTS), **{s: {"steps": w["steps"], "best_rival": w["best_rival"], "lists": {k: {n: {p: {a: (e(b) if isinstance(b, dict) else b) for a, b in y[p].items()} for p in PAIR} for n, y in x.items()} for k, x in w["lists"].items()},
                                                  "against": {k: {p: e(x[p]) for p in PAIR} for k, x in w["against_rivals"].items()}, "came": w["waves"]} for s, w in r["sides"].items()}} for h, r in WV.items()},
    "accounts": {"first": acc["first"], "last": acc["last"], "equity": acc["equity"], "names": acc["names"], "runs": acc["runs"], "curves": {c: {m: round(float(v)) for m, v in zip(t["month"], t[c]) if pd.notna(v)} for t in [pd.read_parquet(out / "curves.parquet")] for c in t.columns if c != "month"}}})
for f in ("quant/models.json", "quant/study.json"):
    print(f, round((HOME / f).stat().st_size / 1024), "KB")
for t in tests:
    print(t["n"], t["what"], t["early"], t["late"], "q", t["q"], "HOLDS" if t["holds"] else "no")
