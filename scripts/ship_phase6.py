"""Puts the results of Phase 5.1 and 6 where the page and the nightly job read them. No calls, nothing is worked out here but the choice the rules ask for.
  ship_phase6.py OUT      -> src/barstore/alpha/study.json"""
import json
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parents[1] / "src/barstore"
sys.path.insert(0, str(HOME.parent))
from barstore.alpha import board as B, engines as E, fusion as U  # noqa: E402

out, HOLDS, PAIR = Path(sys.argv[1]), (5, 10, 21, 42, 63), ("early", "late")
read = lambda n: json.loads((out / n).read_text())
e = lambda x: None if not x else [x["mean"], x["low"], x["high"], x["p"]]
two = lambda x, f=e: {p: f(x.get(p)) for p in PAIR}
J, WV, board = {h: read(f"judge_{h}.json") for h in HOLDS}, {h: read(f"waves_{h}.json") for h in HOLDS}, read("board.json")
wins = [h for h in HOLDS if all((J[h]["gain"]["learned"][p] or {"low": -1})["low"] > 0 for p in PAIR)]
way = "learned" if len(wins) >= 2 else "average"
made = lambda x: x and {"n": x["n"], "net": e(x["net"]), "ex": e(x["ex"]), "right": x["right"]}
keep = (*E.NAMES, *U.WAYS, *[f"without {k}" for k in E.NAMES], "half", "high", "own", "equal", "ridge", "logit", "drift", "chance")
study = {
    "way": way, "wins": wins, "ways": U.WAYS, "weights": {h: read(f"fusion_weights_{h}.json")["learned"]["years"]["next"] for h in HOLDS}, "inputs": U.names("learned"),
    "evidence": {k: {**v["fits"], "holds": v.get("holds"), "proven": v.get("proven", False), "category": {a: {p: {"n": v["all"][a][p]["n"], "net": v["all"][a][p]["net"]} for p in PAIR} for a in ("plan", "held", "ex")}} for k, v in board.items()},
    "skill": {h: {k: two(J[h]["skill"][k]) for k in keep} for h in HOLDS}, "gain": {h: {k: two(x) for k, x in J[h]["gain"].items()} for h in HOLDS},
    "move": {h: {k: two(x) for k, x in J[h]["move"].items()} for h in HOLDS}, "alike": J[21]["alike"],
    "picks": {h: {k: {s: {p: {"net": e(J[h]["picks"][k][s][p]["net"]), "ex": e(J[h]["picks"][k][s][p]["ex"]), "right": J[h]["picks"][k][s][p]["right"]} for p in PAIR} for s in ("buy", "short")} for k in keep if k in J[h]["picks"]} for h in HOLDS},
    "votes": {h: {s: {k: two(x, made) for k, x in v.items()} for s, v in J[h]["votes"].items()} for h in HOLDS}, "pairs": {h: {s: {k: two(x, made) for k, x in v.items()} for s, v in J[h]["pairs"].items()} for h in HOLDS},
    "age": {h: {s: {k: {n: two(y, made) for n, y in x.items()} for k, x in v.items()} for s, v in J[h]["age"].items()} for h in (10, 21, 42)},
    "groups": {k: {"h": h, "rows": [{"group": g["group"], "value": g["value"], "skill": two(g["skill"]), "buy": two(g["buy"], made), "short": two(g["short"], made)} for g in J[h]["groups"][k]]} for k, h in [*[(k, E.ENGINES[k].horizon) for k in E.NAMES], ("average", 21), ("logit", 5), ("drift", 10)]},
    "claims": [{**c, **two(c)} for c in read("claims.json")], "states": B.STATES,
    "waves": {h: {"type": r["type"], "sides": {s: {"base": w["base"], "add": two(w["engines_add"]), "states": {k: {p: {**{a: b for a, b in y.items() if a != "ex"}, "ex": e(y["ex"])} for p, y in x.items()} for k, x in w["states"].items()}, "definitions": w["definitions"], "alike": w["alike"],
                                                   "world": {k: {p: {**{a: b for a, b in y.items() if a != "net"}, "net": e(y["net"])} for p, y in x.items()} for k, x in w["world"].items()},
                                                   "lists": {k: {n: {p: {a: (e(b) if isinstance(b, dict) else b) for a, b in x[p].items()} for p in PAIR} for n, x in y.items()} for k, y in w["lists"].items()}} for s, w in r["sides"].items()}} for h, r in WV.items()},
}
f = HOME / "alpha/study.json"
f.write_text(json.dumps(study, allow_nan=False, separators=(",", ":")))
print(f, round(f.stat().st_size / 1024), "KB; combination used:", way, wins)
