"""For each tested rule: how far the price went after its past signals, from the opportunity database. Writes src/barstore/opportunity/odds.json.
  .venv/bin/python scripts/rule_odds.py [data/lab/phase1] [data/opportunity]"""
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.environ.get("ENGINE_SRC") or str(Path(__file__).resolve().parents[1] / "src"))
from barstore.opportunity import store  # noqa: E402
from barstore.system.rulebook import RESULTS  # noqa: E402

runs, root = Path(sys.argv[1] if len(sys.argv) > 1 else "data/lab/phase1"), sys.argv[2] if len(sys.argv) > 2 else "data/opportunity"
z = pd.concat([pd.read_parquet(f, columns=["n", "side", "ticker", "d", "counted"]) for f in glob.glob(f"{runs}/base_batch_*.parquet")])
z = z[z["counted"]].drop(columns="counted").rename(columns={"d": "date"})
o = store.read(root, outcomes=["up_10", "dn_10", "mfe_21", "mae_21", "state_21"]).drop(columns=["sector", "industry"])
o = o[store.usable(o["state_21"])]
hit = lambda s: s.between(1, 21)
first = {(r["n"], r["side"]): r["since"] or "2014" for r in RESULTS["traded"]}
out = {"all": {"up": round(float(hit(o["up_10"]).mean()), 3), "down": round(float(hit(o["dn_10"]).mean()), 3), "rows": len(o)}}
m = z.merge(o, on=["ticker", "date"])
for (n, side), g in m.groupby(["n", "side"]):
    g = g[g["date"] >= first[(n, side)]]
    for_, against = ("up_10", "dn_10") if side == "buy" else ("dn_10", "up_10")
    a, b = g[for_].where(hit(g[for_]), 99), g[against].where(hit(g[against]), 99)
    out[f"{n} {side}"] = {"rows": len(g), "for": round(float((a < 99).mean()), 3), "against": round(float((b < 99).mean()), 3), "for_first": round(float((a < b).mean()), 3), "against_first": round(float(((b <= a) & (b < 99)).mean()), 3),
                          "best": round(float((g["mfe_21"] if side == "buy" else -g["mae_21"]).median()), 4), "worst": round(float((g["mae_21"] if side == "buy" else -g["mfe_21"]).median()), 4)}
Path(store.__file__).with_name("odds.json").write_text(json.dumps(out, indent=1))
print(json.dumps({k: v for k, v in out.items() if k in ("all", "14 short", "22 buy", "36 buy", "103 short", "28 buy")}))
