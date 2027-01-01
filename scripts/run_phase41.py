"""Phase 4.1: what the repairs change (docs/research/2027-01-01-phase-4-1-and-5-rules.md). No calls.
  run_phase41.py candidates TESTSET OUT CATEGORY            everybody with a setup, evening by evening -> OUT/raw_candidates_CATEGORY.parquet
  run_phase41.py scored DATABASE PHASE3 OUT CATEGORY        their scores, costs and conditions, and the record of the setups with one set of costs -> OUT/candidates_CATEGORY.parquet, OUT/setups_CATEGORY.json
  run_phase41.py results OUT                                -> src/barstore/intel/results.json (setups and rankings)"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from barstore.intel import lifecycle as W, matrix as M, setups as S, study as Y  # noqa: E402
from barstore.opportunity import features as F, store  # noqa: E402

t0, what, rest, INTEL = time.time(), sys.argv[1], sys.argv[2:], HERE / "src/barstore/intel"
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
if what == "candidates":
    from barstore.system.detectors import Data
    src, out, name = rest
    D = Data(src, start="2012-06-01")
    b = W.base(D.c, D.spy)
    x = W.category(name, D.c, D.v, b)
    ok = F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy() & (np.array(D.I) >= "2014-01-01")[:, None]
    z = Y.candidates(name, D, x, b["sd"].to_numpy(), ok)
    z.to_parquet(Path(out) / f"raw_candidates_{name}.parquet", index=False)
    say(name, z["state"].value_counts().to_dict())
elif what == "scored":
    root, phase3, out, name = rest
    w = json.loads((INTEL / "weights.json").read_text())
    z, parts = pd.read_parquet(Path(out) / f"raw_candidates_{name}.parquet"), []
    for y in store.years(root):
        q = store.read(root, features=sorted({*w["used"], *S.NEEDS}), first=y, last=y)
        p = S.places(q, w)
        p = pd.concat([q[["ticker", "date"]], p[[f"potential_{S.HOLD[name]}", f"lean_{S.HOLD[name]}", "tide", "risk_buy", "risk_short"]].astype("float32")], axis=1)
        c = pd.read_parquet(Path(out) / f"conditions/{y}.parquet")
        g = z[z["d"].str[:4] == str(y)].merge(p.rename(columns={"date": "d"}), on=["ticker", "d"], validate="many_to_one").merge(c.rename(columns={"date": "d"}), on=["ticker", "d"], validate="many_to_one")
        for s in (1, -1):
            m = g["side"] == s
            sc = S.scores(g[m], s, S.HOLD[name], g.loc[m, "ready"])
            g.loc[m, list(sc)] = sc
        parts.append(g.drop(columns=["tide", "risk_buy", "risk_short", f"potential_{S.HOLD[name]}", f"lean_{S.HOLD[name]}"]))
    q = M.recost(pd.concat(parts, ignore_index=True))
    q.to_parquet(Path(out) / f"candidates_{name}.parquet", index=False)
    say(name, len(z), "signals", len(q), "with facts")
    facts = pd.concat([pd.read_parquet(f, columns=["ticker", "date", "f_dollars", "f_vol_21", "f_si"]) for f in sorted((Path(out) / "conditions").glob("*.parquet"))], ignore_index=True).rename(columns={"date": "d"})
    t = pd.read_parquet(f"{phase3}/trades_{name}.parquet", columns=["kind", "side", "exit", "ticker", "d", "exit_day", "days", "net", "ex", "cost"]).merge(facts, on=["ticker", "d"], validate="many_to_one")
    t, res = M.recost(t), []
    for kind in S.TYPES:
        for s in (1, -1):
            g = t[t["kind"].eq(kind) & t["side"].eq(s)]
            r = {"category": name, "kind": kind, "side": s, "hold": S.HOLD[name], "exits": {e: Y.setup(g[g["exit"] == e], S.HOLD[name]) for e in S.EXITS}}
            r["grade"], r["ranking"] = Y.grade(r["exits"][S.MAIN.get(kind, "stop")]), Y.ranking(q[q["kind"].eq(kind) & q["side"].eq(s)], S.HOLD[name])
            res.append(r)
    (Path(out) / f"setups_{name}.json").write_text(json.dumps(res))
    say(name, {(r["kind"], r["side"]): r["grade"] for r in res})
else:
    out = Path(rest[0])
    res = json.loads((INTEL / "results.json").read_text())
    res["setups"] = [r for n in W.CATEGORIES for r in json.loads((out / f"setups_{n}.json").read_text())]
    k = pd.concat([pd.read_parquet(out / f"candidates_{n}.parquet", columns=["category", "side", "d", "ex", *S.SCORES, "rank"]) for n in W.CATEGORIES], ignore_index=True)
    res["ranking"] = {s: Y.ranking(k[k["side"] == v].reset_index(drop=True), 63) for s, v in (("buy", 1), ("short", -1))}
    (INTEL / "results.json").write_text(json.dumps(res))
say("done")
