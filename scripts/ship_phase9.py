"""Keep what the pages need of the phase 9 study with the code: src/barstore/trade/portfolio_study.json. No calls.
    ship_phase9.py OUT SECOND WAVES_BEFORE WAVES_AFTER DAY        (WAVES_BEFORE = same: keep the table of what 8.1 changed)
OUT and SECOND are two independent runs; nothing is kept unless every result and the manifest are the same byte for byte. WAVES_BEFORE, WAVES_AFTER: folders with waves_H.json of phase 8 before and after the correction."""
import json
import sys
from pathlib import Path

out, second, before, after = map(Path, sys.argv[1:5])
FILES = ("capacity", "accounts", "hedges", "waves", "verdicts", "manifest")
differ = [n for n in FILES if (out / f"{n}.json").read_bytes() != (second / f"{n}.json").read_bytes()]
if differ:
    raise SystemExit(f"two runs disagree, nothing kept: {', '.join(differ)}")
d = {n: json.loads((out / f"{n}.json").read_text()) for n in FILES}
PAIR = ("early", "late")
four = lambda x: x and [x[k] for k in ("mean", "low", "high", "p")]
KEEP = ("a_year", "swing", "sharpe", "sortino", "fall", "calmar", "beta", "tracking", "information", "ahead", "spy", "same_exposure", "exposure", "gross", "turnover", "costs", "borrowed", "months_up", "longest_under", "alpha", "alpha_all", "names", "shorts")
acc = lambda x: {p: {k: x[p][k] for k in KEEP} for p in PAIR}
target = Path(__file__).resolve().parents[1] / "src/barstore/trade/portfolio_study.json"
if str(before) == "same":                     # what the correction of 8.1 changed stays as it was measured then
    fixed = json.loads(target.read_text())["fixed"]
else:
    old, new = ({h: json.loads((f / f"waves_{h}.json").read_text()) for h in (5, 10, 21, 42, 63)} for f in (before, after))
    L = "learned, best 20"
    fixed = {h: {p: {"outcomes": {k: v for k, v in new[h]["outcomes"][p].items()}, **{k: [old[h]["lists"][L][p][k], new[h]["lists"][L][p][k]] for k in ("right", "usual", "recall", "net", "ex")}} for p in PAIR} for h in old}
w = d["waves"]
FIRST = ["S&P 500", "baseline", "long only", "volatility-adjusted", "baseline at the size of: volatility-adjusted", "risk-constrained", "baseline at the size of: risk-constrained", "by each stock's swings", "index hedge", "matched short", "matched short, hard case", "existing long/short"]
line = lambda x: dict(sorted(x.items(), key=lambda v: FIRST.index(v[0])))
SELL = ["autumn 2018", "virus 2020", "bear market 2022", "August 2024", "spring 2025"]
res = {"made": sys.argv[5], "verdicts": {n: {"words": v["words"], "chance": v["chance"], "held": v["held"], **{p: four(v[p]) for p in PAIR}} for n, v in d["verdicts"].items()},
       "accounts": line({n: acc(x) for n, x in d["accounts"]["accounts"].items()}), "spy": d["accounts"]["spy"], "random": d["accounts"]["random"], "size": d["accounts"]["dial"],
       "hedges": line({n: acc(x) | {"matched": x["matched_share"]} for n, x in d["hedges"]["accounts"].items()}), "capacity": d["capacity"], "partners": d["hedges"]["found"]["found"],
       "explain": line({**d["accounts"]["explain"], **{n: x for n, x in d["hedges"]["explain"].items() if n != "long only"}}), "falls": {k: line({**d["accounts"]["worst_falls"][k], **{n: v for n, v in d["hedges"]["worst_falls"][k].items() if n != "long only"}}) for k in SELL},
       "waves": {k: w[k] for k in w if k not in ("hyp", "made", "n")}, "fixed": fixed, "manifest": {k: d["manifest"][k] for k in ("inputs", "code", "packages", "python", "settings", "seeds")}}
f = target
f.write_text(json.dumps(res, separators=(",", ":"), allow_nan=False))
print(f"kept {f.stat().st_size // 1024} KB, {sum(v['held'] for v in res['verdicts'].values())} of {len(res['verdicts'])} held")
