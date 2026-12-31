"""Does keeping only the five most traded signals of an evening help? For each rule, on evenings with more than five new signals: those five against the rest, from the trades of phase1_final.py.
Fixed before running: five, by dollars traded a day at the signal; the difference is taken evening by evening, so both groups met the same market.
  python selection_quality.py RUNS [DATABASE]"""
import sys, os, glob, json, warnings, pandas as pd
warnings.filterwarnings("ignore"); sys.path.insert(0, os.environ.get("ENGINE_SRC", "src"))
from barstore.lab import evidence as V; from barstore.opportunity import store; from barstore.system.rulebook import RESULTS
runs, root = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "data/opportunity"
z = pd.concat([pd.read_parquet(f) for f in glob.glob(f"{runs}/base_batch_*.parquet")]); z = z[z.counted].rename(columns={"d": "date"})
z = z.merge(store.read(root, features=["dollars"])[["ticker", "date", "dollars"]], on=["ticker", "date"], how="inner"); g = z.groupby(["n", "side", "date"])
z["place"], z["of"] = g.dollars.rank(ascending=False, method="first"), g.dollars.transform("size"); z = z[z.of > 5]; z["top"] = z.place <= 5; rows = []
for (n, side), x in [*z.groupby(["n", "side"]), *((("all", s), y) for s, y in z.groupby("side"))]:
    d = x.groupby(["n", "date", "top"]).ex.mean().unstack(); d = (d[True] - d[False]).reset_index(name="gap"); b = V.bootstrap(d.gap, d.date, x.days.mean()) if len(d) > 60 else None
    if b: rows.append({"n": n, "side": side, "evenings": len(d), "five": round(x.ex[x.top].mean() * 100, 2), "rest": round(x.ex[~x.top].mean() * 100, 2), "gap": round(b["mean"] * 100, 2), "low": round(b["low"] * 100, 2), "high": round(b["high"] * 100, 2)})
grade = {(r["n"], r["side"]): r["grade"] for r in RESULTS["traded"]}; print(pd.DataFrame(rows).assign(grade=lambda t: [grade.get((a, b)) for a, b in zip(t.n, t.side)]).to_string()); json.dump(rows, open(f"{runs}/selection.json", "w"))
