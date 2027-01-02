"""Keep what the evening board and the pages need of the phase 8 studies with the code: src/barstore/regime/study.json. No calls.
    ship_phase8.py OUT SECOND DAY
OUT and SECOND are two independent runs of the same studies. Three of about 180 runs went wrong by themselves (empty dates in memory; the cause was not found), so nothing is kept unless both say exactly the same."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from barstore.regime import stock as S, suit  # noqa: E402

out, second, made = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
FILES = ("verdicts", "suit", "market", "turns", "momentum", "compression", "breakouts", "controls", *(f"waves_{h}" for h in (5, 10, 21, 42, 63)))
differ = [n for n in FILES if (out / f"{n}.json").read_bytes() != (second / f"{n}.json").read_bytes()]
if differ:
    raise SystemExit(f"two runs disagree, nothing kept: {', '.join(differ)}")
d = {n: json.loads((out / f"{n}.json").read_text()) for n in FILES}
PAIR, su = ("early", "late"), d["suit"]
four = lambda x: x if x is None or isinstance(x, list) else [x["mean"], x["low"], x["high"], x["p"]]
three = lambda c: {p: [c[p]["n"], c[p]["net"], c[p]["ex"]] for p in PAIR}

verdicts = d["verdicts"]
for n in suit.CONDITION:                                                                  # what was made without the condition, and how often it held
    for a, b in zip(verdicts[n]["parts"], su[n]["parts"]):
        a |= {"made_rest": b["made_rest"], "made_all": b["made_all"], "share": b["share"], "days": b["days"]}
acc = lambda x: x and {k: x[k] for k in ("a_year", "fall", "sharpe", "exposure", "same_exposure") if k in x}
waves = {}
for h in (5, 10, 21, 42, 63):
    w = d[f"waves_{h}"]
    waves[h] = {"wave": w["wave"], "questions": {k: {"usual": v["usual"], "skill": {p: four(v["skill"][p]) for p in PAIR}, "leans_on": [x[0] for x in v["leans_on"][:3]]} for k, v in w["questions"].items()},
                "lists": {k: {p: {c: v[p][c] for c in ("n", "right", "usual", "recall", "net", "ex", "against", "left")} for p in PAIR} for k, v in w["lists"].items()}, "missed": w["missed"], "controls": w["controls"], "left": w["left"],
                "right": {p: four(w["right"][p]) for p in PAIR}, "more": {p: four(w["more"][p]) for p in PAIR}}
turn = {k: {"name": v["name"], "was": "; ".join(S.TURNS[k][1:]) if k in S.TURNS else "Its group changes from weak to recovery or emerging leadership",
            **{p: {c: v[p][c] for c in ("cases", "confirmed", "lead", "net", "ex", "net_waiting", "already_units")} | {"matched": four(v[p]["matched"])} for p in PAIR}} for k, v in d["turns"]["turns"].items()}
res = {"made": made, "cells": {k: {n: three(c) for n, c in v.items() if c["early"]["n"] + c["late"]["n"]} for k, v in su["cells"].items()}, "all": {k: three(v) for k, v in su["all"].items()}, "verdicts": verdicts,
       "accounts": {k: {n: {p: acc(x.get(p)) for p in PAIR} for n, x in v.items()} for k, v in su["accounts"].items()}, "market": d["market"], "turns": turn, "waves": waves,
       "momentum": {n: {p: acc(x[p]) | {"alpha": x[p]["alpha"][:3]} for p in PAIR} for n, x in d["momentum"]["accounts"].items()},
       "breakouts": {k: {"n": v["n"], "real": v["real"], "false": v["false"], "taken": v["taken"], "plans": {n: {"made": {p: x["made"][p].get("by_opp") for p in PAIR}, "better": x["better"] and {p: four(x["better"][p]) for p in PAIR}} for n, x in v["plans"].items()}} for k, v in d["breakouts"].items()},
       "controls": {"planted": {k: [v["gain found"], v["loss found"]] for k, v in d["controls"]["planted"].items()}, "nothing": d["controls"]["nothing"]}}
f = ROOT / "src/barstore/regime/study.json"
f.write_text(json.dumps(res, separators=(",", ":"), allow_nan=False))
print(f"kept {f.stat().st_size // 1024} KB: {len(res['cells'])} strategies, {sum(v['held'] for v in verdicts.values())} of {len(verdicts)} ideas held, {sum(v['usable'] for v in verdicts.values())} usable")
