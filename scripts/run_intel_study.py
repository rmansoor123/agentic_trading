"""The Phase 3 study (barstore/intel/study.py). No calls.
  run_intel_study.py weights FOLDER_OF_DATABASE            learns potential and direction on 2014 to 2020 -> src/barstore/intel/weights.json
  run_intel_study.py trades TESTSET DATABASE OUT CATEGORY  one category (run the four at the same time)
  run_intel_study.py ignition DATABASE OUT CATEGORY        the score for stocks near a level
  run_intel_study.py context TESTSET DATABASE OUT TRADES   market states, groups, what follows each stage, strategies that overlap
  run_intel_study.py lab OUT DATABASE TRADES FOLDER        every past trade with its scores, for the Lab page
  run_intel_study.py report OUT DATABASE                   -> src/barstore/intel/results.json"""
import json
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from barstore.intel import lifecycle as W, setups as S, study as Y  # noqa: E402
from barstore.opportunity import features as F, store, waves as P  # noqa: E402

t0, what, INTEL = time.time(), sys.argv[1], HERE / "src/barstore/intel"
if what == "weights":
    z = P.sample(sys.argv[2])
    X, day, out = P.design(z), z["date"].to_numpy(str), {}
    days = np.sort(np.unique(day))
    for h in S.HOLD.values():
        old, m = np.isin(day, days[days < P.SPLIT][:-(h // P.STEP + 2)]), P.moves(z, h, True)
        up, down = m["up"].to_numpy(), m["down"].to_numpy()
        big = np.where(np.isfinite(up), np.fmax(up, down), np.nan)
        way = np.where((big > 0) & (up != down), up, np.nan)
        out[h] = {"potential": [round(float(v), 6) for v in P.learn(X[old], big[old], day[old])], "direction": [round(float(v), 6) for v in P.learn(X[old], way[old], day[old])]}
    (INTEL / "weights.json").write_text(json.dumps({"learned": "2014 to 2020", "used": P.USED, "horizons": out}))
elif what == "trades":
    from barstore.system.detectors import Data
    src, root, to, name = sys.argv[2], sys.argv[3], Path(sys.argv[4]), sys.argv[5]
    to.mkdir(exist_ok=True)
    D = Data(src, start="2012-06-01")
    b = W.base(D.c, D.spy)
    x = W.category(name, D.c, D.v, b)
    ok = F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy() & (np.array(D.I) >= "2014-01-01")[:, None]
    (to / f"igniting_{name}.json").write_text(json.dumps(Y.igniting(name, D, b, x, ok)))
    print(name, "igniting", round(time.time() - t0), flush=True)
    only = tuple(sys.argv[6].split(",")) if len(sys.argv) > 6 else tuple(S.TYPES)                # some setups only: the others stay as they are in the file
    z = Y.trades(name, D, b, x, ok, kinds=only)
    if len(sys.argv) > 6:
        old = pd.read_parquet(to / f"raw_{name}.parquet")
        z = pd.concat([old[~old["kind"].isin(only)], z], ignore_index=True)
    z.to_parquet(to / f"raw_{name}.parquet", index=False)
    print(name, len(z), "trades", round(time.time() - t0), "s")
elif what == "ignition":
    root, to, name = sys.argv[2], Path(sys.argv[3]), sys.argv[4]
    (to / f"ignition_{name}.json").write_text(json.dumps(Y.ignition(name, root)))
elif what == "context":
    from barstore.system.detectors import Data
    src, root, to = sys.argv[2], sys.argv[3], Path(sys.argv[4])
    D = Data(src, start="2013-01-01")
    ok = F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy()
    t = pd.read_parquet(sys.argv[5], columns=["n", "side", "ticker", "d"])
    (to / "context.json").write_text(json.dumps({"groups": Y.after_groups(D, ok), "market": Y.after_market(root), "follow": Y.follow(root), "overlap": Y.overlap(t)}))
elif what == "lab":
    from barstore.intel import lab
    lab.build(Path(sys.argv[2]), sys.argv[3], pd.read_parquet(sys.argv[4], columns=["n", "side", "ticker", "d"]), Path(sys.argv[5]))
else:
    to, root = Path(sys.argv[2]), sys.argv[3]
    w = json.loads((INTEL / "weights.json").read_text())
    need = sorted({*w["used"], *S.NEEDS})
    parts = []
    for y in store.years(root):
        q = store.read(root, features=need, first=y, last=y)
        parts.append(pd.concat([q[["ticker", "date"]], S.places(q, w).astype("float32")], axis=1))
    p = pd.concat(parts, ignore_index=True).set_index(["ticker", "date"])
    print("places", round(time.time() - t0), flush=True)
    res = {"igniting": [r for n in W.CATEGORIES for r in json.loads((to / f"igniting_{n}.json").read_text())], "setups": []}
    kept = []
    for n in W.CATEGORIES:
        z = pd.read_parquet(to / f"raw_{n}.parquet")
        at = p.reindex(pd.MultiIndex.from_arrays([z["ticker"], z["d"]]))
        z = z.loc[at["tide"].notna().to_numpy()].reset_index(drop=True)
        at = at[at["tide"].notna()].reset_index(drop=True)
        for s in (1, -1):
            m = z["side"].eq(s).to_numpy()
            q = S.scores(at[m], s, S.HOLD[n], z.loc[m, "ready"])
            for c in q:
                z.loc[m, c] = q[c].to_numpy()
        z.to_parquet(to / f"trades_{n}.parquet", index=False)
        for kind in S.TYPES:
            for s in (1, -1):
                q = z[z["kind"].eq(kind) & z["side"].eq(s)]
                r = {"category": n, "kind": kind, "side": s, "hold": S.HOLD[n], "exits": {e: Y.setup(q[q["exit"] == e], S.HOLD[n]) for e in S.EXITS}}
                r["grade"], r["ranking"] = Y.grade(r["exits"][S.MAIN.get(kind, "stop")]), Y.ranking(q[q["exit"] == S.MAIN.get(kind, "stop")].reset_index(drop=True), S.HOLD[n])
                res["setups"].append(r)
        kept.append(z[z["exit"] == z["kind"].map(S.MAIN).fillna("stop")])
        print(n, round(time.time() - t0), flush=True)
    k = pd.concat(kept, ignore_index=True)
    res["ranking"] = {s: Y.ranking(k[k["side"] == v].reset_index(drop=True), 63) for s, v in (("buy", 1), ("short", -1))}
    res |= json.loads((to / "context.json").read_text())
    ig = {n: json.loads((to / f"ignition_{n}.json").read_text()) for n in W.CATEGORIES}
    w["ignition"] = {n: {u: {k: v[k] for k in ("used", "weights", "tenths")} for u, v in x.items()} for n, x in ig.items()}
    (INTEL / "weights.json").write_text(json.dumps(w))
    res["ignition"] = {n: {u: {k: v for k, v in q.items() if k not in ("used", "weights")} for u, q in x.items()} for n, x in ig.items()}
    (INTEL / "results.json").write_text(json.dumps(res))
print("done", round(time.time() - t0), "s")
