"""Keep what the nightly board and the pages need of the phase 7 studies with the code: src/barstore/trade/study.json and cube/H_SIDE.json. No calls.
    ship_phase7.py OUT DAY"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from barstore.lab import evidence as V  # noqa: E402
from barstore.trade import rules as R  # noqa: E402

out, made = Path(sys.argv[1]), sys.argv[2]
js, PAIR, HOLDS = (lambda n: json.loads((out / n).read_text())), ("early", "late"), (5, 10, 21, 42, 63)
judge = {(h, s): js(f"judge/{h}_{s}.json") for h in HOLDS for s in (1, -1)}
word, key = {1: "buy", -1: "short"}, lambda h, s: f"{'buy' if s > 0 else 'short'}|{h}"
four = lambda r: r and ([r["mean"], r["low"], r["high"], r["p"]] if isinstance(r, dict) else r)
two = lambda x: {p: four(x.get(p)) for p in PAIR}

# the evidence behind each category, side and time, under the full name of the strategy
evidence = {}
for (h, s), r in judge.items():
    for k in r["kinds"]:
        a, held, p = r["evidence"][f"{k}|{h}|{r['use']}"], r["evidence"][f"{k}|{h}|now.none.time"], R.USUAL if r["use"] == "usual plan" else R.plan(r["use"])
        evidence[f"{k}|{word[s]}|{h}"] = {"strategy": R.strategy(k, word[s], h, p), "plan": p.id, **{q: {**a[q], "opportunities": a[q]["n"], "n": a[q].get("trades", 0), "net": a[q].get("net")} for q in PAIR}, "held": {q: {"n": held[q].get("trades", 0), "net": held[q].get("net"), "sure": held[q].get("net_sure"), "ex": held[q].get("ex")} for q in PAIR}}
luck = V.holm([max((e[q].get("net_sure") or [0, 0, 0, 1.0])[3] for q in PAIR) for e in evidence.values()])
for e, c in zip(evidence.values(), luck):
    e["chance"] = round(c, 4)
    e["proven"] = bool(c < .05 and all((e[q].get("net_sure") or [0, -1])[1] > 0 for q in PAIR))

# the sixteen hypotheses, corrected together; one that speaks of several holding times must hold at each
b, W, C, M, K = lambda h, n, f: two(judge[(h, 1)]["better"][n][f]), {h: js(f"waves_{h}.json") for h in HOLDS}, js("conditions.json"), js("momentum.json"), js("catalysts.json")
breaks = {h: js(f"breakouts_{h}.json") for h in (10, 21)}
alpha = M["accounts"]["63 sessions, 50 names"]
H = [
    ("Buys over 42 and 63 sessions: a wide stop makes more than the usual stop", {f"{h} sessions": b(h, "now.wide.time", "stop") for h in (42, 63)}, "money"),
    ("Buys over 21 to 63: protecting a profit makes more than holding to the end", {f"{h} sessions": b(h, "now.wide.lock", "exit") for h in (21, 42, 63)}, "money"),
    ("Buys over 21 to 63: waiting for a pullback makes more than buying now", {f"{h} sessions": b(h, "pullback.wide.time", "entry") for h in (21, 42, 63)}, "money"),
    ("Breakouts: waiting for confirmation makes more than entering now", {"10 sessions": two(breaks[10]["both"]["confirm"])}, "money"),
    ("Breakouts: waiting until volume calms makes more than entering now", {"10 sessions": two(breaks[10]["both"]["calm"])}, "money"),
    ("Momentum buys beat stocks of the same sector, swings and beta", {"63 sessions": two(M["matched"]["63"])}, "money"),
    ("The momentum account of 50 names earns more than its market exposure explains", {"a year": {p: [*alpha[p]["alpha"][:3], alpha[p]["alpha"][3]] for p in PAIR}}, "money"),
    ("After a beat and a rise that still holds five sessions later, buys beat the average stock", {"42 sessions": {p: K["sides"]["buy"]["42"]["agree, still holds"][p]["ex"] for p in PAIR}}, "money"),
    ("After a miss and a fall that still holds, shorts do", {"42 sessions": {p: K["sides"]["short"]["42"]["agree, still holds"][p]["ex"] for p in PAIR}}, "money"),
    ("Waves: entering when one forms makes more than waiting until it ignites", {f"{h} sessions": two(W[h]["ignite"]) for h in (21, 42)}, "money"),
    ("Waves: leaving when one is exhausted makes more than holding to the end", {f"{h} sessions": two(W[h]["tired"]) for h in (21, 42)}, "money"),
    ("Compression points to larger moves than a stock's own swings explain", {"10 sessions": two(C["12"])}, "rank"),
    ("The catalyst engine orders stocks better soon after a report", {"10 sessions": two(C["13"])}, "rank"),
    ("Strength turning orders strong stocks better than weak ones", {"21 sessions": two(C["14"])}, "rank"),
    ("Sector leadership orders stocks the right way", {"63 sessions": two(C["15"])}, "rank"),
    ("Momentum buys sized by swings have a better return for their risk than equal dollars", {"a day, at the same swing": two(M["16"])}, "money"),
]
p = [max(1.0 if x[q] is None else x[q][3] for x in parts.values() for q in PAIR) for _, parts, _ in H]
hypotheses = [{"n": i + 1, "text": t, "parts": parts, "unit": u, "chance": round(c, 4), "holds": bool(c < .05 and all(x[q] and x[q][1] > 0 for x in parts.values() for q in PAIR))} for i, ((t, parts, u), c) in enumerate(zip(H, V.holm(p)))]

by = lambda f: {key(h, s): f(judge[(h, s)], h, s) for h, s in judge}
accounts = {**{key(h, s): js(f"accounts/{h}_{s}.json") for h, s in judge}, **{f"both|{h}": js(f"accounts/{h}_0.json") for h in HOLDS}}
size = {k: {n: v for n, v in x.items() if n.split("|")[0] in ("usual plan", "now.wide.time")} for k, x in accounts.items()}
res = {"made": made, "engine": R.ENGINE, "hypotheses": hypotheses, "evidence": evidence, "use": by(lambda r, h, s: r["use"]), "opportunities": by(lambda r, h, s: r["n"]),
       "plans": {n: q.words() | {"id": q.id} for n, q in {**R.trials(), **R.BREAK_TRIALS}.items()}, "compared": by(lambda r, h, s: {n: {"made": r["plans"][n], "better": r["better"].get(n)} for n in r["plans"]}), "waiting": by(lambda r, h, s: r["waiting"]), "ways_out": by(lambda r, h, s: r["ways_out"]), "year_by_year": by(lambda r, h, s: r["year_by_year"]),
       "accounts": {k: {n.split("|")[0]: v for n, v in x.items() if n.endswith("|equal")} for k, x in accounts.items()}, "sizes": size, "size_words": R.SIZES, "breakouts": breaks, "waves": W, "catalysts": K, "conditions": C, "momentum": M, "ranges": {key(h, s): js(f"ranges/{h}_{s}.json") for h, s in judge},
       "readiness": {key(h, s): js(f"readiness/{h}_{s}.json") for h, s in judge}, "effects": js("effects.json")}
home = ROOT / "src/barstore/trade"
(home / "study.json").write_text(json.dumps(res, allow_nan=False, separators=(",", ":")))
(home / "cube").mkdir(exist_ok=True)
for h, s in judge:
    shutil.copyfile(out / f"cube/{h}_{s}.json", home / f"cube/{h}_{word[s]}.json")
print(f"{(home / 'study.json').stat().st_size / 1e6:.1f} MB")
f = lambda x: "none" if x is None else f"{100 * x[0]:+.2f} [{100 * x[1]:+.2f}, {100 * x[2]:+.2f}]"
for h in hypotheses:
    print(h["n"], h["text"][:70], "HOLDS" if h["holds"] else "no", h["chance"], {k: [f(v[p]) for p in PAIR] for k, v in h["parts"].items()})
for k, e in evidence.items():
    print(f"{k:22s} n {e['early']['n']:6d} {e['late']['n']:6d} net {e['early']['net']} {e['late']['net']} ex {e['late'].get('ex')} held {e['held']['early']['net']} {e['held']['late']['net']}", "PROVEN" if e["proven"] else "", "paid" if all((e[p]["net"] or 0) > 0 for p in PAIR) else "")
