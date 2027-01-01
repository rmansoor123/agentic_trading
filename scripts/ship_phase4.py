"""Puts the results of Phase 4 where the pages and the nightly job read them. No calls, no new numbers.
  ship_phase4.py OUT [DATA]     -> src/barstore/intel/{answers,research,matrix}.json, src/barstore/book/account.json, and DATA/opportunity/alike.parquet (past cases the evening compares with)"""
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

HOME = Path(__file__).resolve().parents[1] / "src/barstore"
sys.path.insert(0, str(HOME.parent))
from barstore.intel import answers as A, matrix as M  # noqa: E402

out = Path(sys.argv[1])
read = lambda n: json.loads((out / n).read_text())
put = lambda p, x: p.write_text(json.dumps(x, allow_nan=False, separators=(",", ":")))
e = lambda x: None if not x else [x["mean"], x["low"], x["high"], x["p"]]

books = {h: read(f"answers_{h}.json") for h in A.SIZES}
keep = [f"{k}{p}" for k in ("grid_up", "grid_dn", "base_up", "base_dn", "magnitude", "duration", "fall", "rise", "dip", "pop") for p in ("", "_check")]
put(HOME / "intel/answers.json", {"learned": "2014 to 2020", "used": A.USED, "horizons": {str(h): {"weights": b["weights"], "beats": {q: b["check"][q]["beats"] for q in A.QUESTIONS}, **{k: b[k] for k in keep}} for h, b in books.items() if h in (5, 21, 63, 126)}})
answers = [{"h": h, "question": q, "words": A.WORDS[q], "rival": A.QUESTIONS[q][1][0], "learn": e(b["check"][q]["learn"]["order"]), "check": e(b["check"][q]["check"]["order"]), "simple": e(b["check"][q]["check"]["rival"]), "gain": e(b["check"][q]["check"]["gain"]), "beats": b["check"][q]["beats"],
            "why": [w["feature"] for w in b["check"][q]["why"][:3]]} for h, b in books.items() for q in A.QUESTIONS]
lists = [{"h": h, "side": s, "period": p, "net": e(x["net"]), "ex": e(x["ex"]), "rows": x["rows"]} for h, b in books.items() for s, l in b["lists"].items() for p, x in l.items()]
stages, catalysts = [], []
for c in ("micro", "short", "medium", "long"):
    z = read(f"stages_{c}.json")
    slim = lambda r: {**{k: v for k, v in r.items() if k not in ("learn", "check")}, **{f"{p}_{k}": e(r[p][k]) for p in ("learn", "check") for k in ("net", "ex")}}
    stages += [slim(r) for r in z["stages"]]
    catalysts += [slim(r) for r in z["catalysts"]]
others = {h: {"rows": x["rows"], "facts": [{"feature": r["feature"], **{k: r[k]["mean"] for k in r if k.endswith(("_learn", "_check"))}, "rise_holds": r["rise_holds"], "fall_holds": r["fall_holds"], "sets_apart": r["sets_apart"]} for r in x["facts"]]} for h, x in read("others.json").items()}
put(HOME / "intel/research.json", {"sizes": {str(k): v for k, v in A.SIZES.items()}, "own": A.OWN, "answers": answers, "lists": lists, "detect": [r for h in (21, 63, 126) for r in read(f"detect_{h}.json")], "stages": stages, "catalysts": catalysts, "others": others, "alike": read("alike.json"),
                                   "replay": [read(f.name) for f in sorted(out.glob("reconcile_*.json"))]})
m = read("matrix.json")
both = lambda c, k: None if not c["all"][k] else c["all"][k]
cells = [{"rule": c["rule"], "axis": c["axis"], "value": c["value"], "n": c["n"], **{k: c[k] for k in ("label", "lead", "risk", "confidence", "found", "held")}, "net": both(c, "net") and both(c, "net")["mean"], "low": both(c, "net") and both(c, "net")["low"], "high": both(c, "net") and both(c, "net")["high"],
          "ex": both(c, "ex") and both(c, "ex")["mean"], **{f"{p}_{k}": c[p][k] and c[p][k]["mean"] for p in ("learn", "check") for k in ("net", "ex")}} for c in m["cells"]]
put(HOME / "intel/matrix.json", {"axes": {a: {"title": t, "values": list(v)} for a, (t, v) in M.AXES.items()}, "labels": M.LABEL, "summary": m["summary"], "cells": cells, "high_from": m["high_from"],
                                 "hypotheses": [{k: (e(v) if k in ("learn", "check", "learn_net", "check_net") else {a: e(b) for a, b in v.items()} if k == "before_costs" else v) for k, v in h.items()} for h in m["hypotheses"]],
                                 "rankers": {k: {n: {p: {a: (e(b) if a in ("gap", "net", "ex") else b) for a, b in x[p].items()} for p in x} for n, x in v.items()} for k, v in m["rankers"].items()},
                                 "pairs": [{k: (e(v) if k in ("learn", "check") else v) for k, v in r.items() if k != "same_side"} for r in m["pairs"] if r["kind"]]})
a = read("book_accounts.json")
c = pd.read_parquet(out / "book_curves.parquet")
rivals = pd.read_parquet(out / "book_rivals.parquet").set_index("date")
month = lambda s: s.groupby(s.index.str[:7]).last()
show = sorted({a["chosen"], "Every day", "Every month, names kept", "Every week, names kept, liquid only"})
hold = [r for r in a["runs"] if r["version"] == a["chosen"] and r["side"] == "both"]
print("account under", [(r["run"], r["check"].get("a_year")) for r in hold if not r["run"].startswith("random")])
curves = {f"{v}|{side}|{run}": month(c[(c["version"] == v) & (c["side"] == side) & (c["run"] == run)].set_index("date")["equity"]).round(0).to_dict() for v in show for side in ("both", "buys") for run in ("net", "gross")}
curves |= {k: (200_000 * month((1 + rivals[k]).cumprod())).round(0).to_dict() for k in ("spy", "average")}
put(HOME / "book/account.json", {**{k: a[k] for k in ("chosen", "equity", "first", "last", "cut")}, "runs": a["runs"], "curves": curves, "shown": show, "anatomy": read("book_anatomy.json")})
if len(sys.argv) > 2:
    shutil.copyfile(out / "alike.parquet", Path(sys.argv[2]) / "opportunity/alike.parquet")
for f in ("intel/answers.json", "intel/research.json", "intel/matrix.json", "book/account.json"):
    print(f, round((HOME / f).stat().st_size / 1024), "KB")
