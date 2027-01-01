"""Acceptance gate of Phase 4.1 on real data (docs/research/2027-01-01-phase-4-1-and-5-rules.md, G2 and G3). No calls.
  check_phase41.py limits OUT                       G2: cash of buys-only accounts, gross value after fills that add risk, over every run of the account study -> OUT/gate_limits.json
  check_phase41.py cut TESTSET OUT DAY [ENDINGS]    G3: the account and the wave labels worked out from data that ends on DAY, next to the same from all data -> OUT/gate_cut_DAY.json"""
import json
import os
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

if sys.argv[1] == "limits":
    out = Path(sys.argv[2])
    runs = json.loads((out / "book_accounts.json").read_text())["runs"]
    parts = [(r, r[p]) for r in runs for p in ("learn", "check") if "most_gross" in r[p]]
    row = {"runs": len(runs), "buys_least_cash": min(x["least_cash"] for r, x in parts if r["side"] == "buys"), "most_gross": max(x["most_gross"] for _, x in parts), "margin_calls": sum(x["calls"] for _, x in parts)}
    row["passes"] = row["buys_least_cash"] >= -1e-6 and row["most_gross"] <= 2 + 1e-6
    (out / "gate_limits.json").write_text(json.dumps(row))
    print(row)
else:
    from barstore.book import account as A
    from barstore.intel import answers as Q, lifecycle as W
    from barstore.opportunity import features as F
    from barstore.system.detectors import Data
    src, out, cut = Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
    with tempfile.TemporaryDirectory() as tmp:
        for f in src.iterdir():
            if f.name not in ("bars.parquet", "corporate_actions.parquet"):
                os.symlink(f.resolve(), Path(tmp, f.name))
        pq.write_table(pq.read_table(src / "bars.parquet", filters=[("date", "<=", cut)]), Path(tmp, "bars.parquet"))
        x = pd.read_parquet(src / "corporate_actions.parquet")
        # Later dividends go. Later splits stay: the vendor has restated the old dividends for them, and taking that back (splits.dividends_as_traded) needs the list. They change units, not what a price did.
        x[(x["ex_date"].astype(str) <= cut) | x["type"].eq("split")].to_parquet(Path(tmp, "corporate_actions.parquet"))
        first = str(int(cut[:4]) - 3) + cut[4:]
        s = pd.read_parquet(out / "book_scores.parquet", filters=[("date", ">=", first), ("date", "<=", cut)])
        row = {"cut": cut, "account": {}}
        full, part = A.load(str(src), s), A.load(tmp, s)
        n = len(part.days)
        for v in [v for v in A.VERSIONS if v.name in ("A 21st a day", "Every month, names kept", "Every week")]:
            a, b = A.run(full, v, last=n - 1)["equity"], A.run(part, v)["equity"]
            row["account"][v.name] = {"sessions": len(b), "largest_gap": float((a / b - 1).abs().max()), "same_days": bool(a.index.equals(b.index))}
        del full, part
        k = None
        for name, folder in (("full", str(src)), ("cut", tmp)):
            D = Data(folder, start=first)
            b = W.base(D.c, D.spy)
            if k is None:
                ok = F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy() & (np.array(D.I)[:, None] <= cut)          # the rows the studies use
                t, j = np.nonzero(ok)
                i = np.random.default_rng(0).choice(len(t), 200_000, replace=False)
                k = pd.DataFrame({"date": np.array(D.I)[t[i]], "ticker": np.array(D.cols)[j[i]]})
            day, col = pd.Index(D.I), pd.Index(D.cols)
            t, j = day.get_indexer(k["date"]), col.get_indexer(k["ticker"])
            m = (t >= 0) & (j >= 0)
            z = Q.follow({"open": D.o.to_numpy("float32"), "high": D.h.to_numpy("float32"), "low": D.l.to_numpy("float32")}, b["own"].to_numpy("float32"), b["sd"].to_numpy("float32"), t[m], j[m], (5, 21, 63), D.doubted, Q.unproven(D))
            for c in [f"{u}_{h}" for h in (5, 21, 63) for u in ("up", "dn")]:
                k.loc[m, f"{c}_{name}"] = z[c]
            k[f"there_{name}"] = m
            del D, b
        seen = [c[:-4] for c in k if c.endswith("_cut") and not c.startswith("there")]
        known = {c: k[f"{c}_cut"].notna() for c in seen}
        row["labels"] = {"rows": len(k), "missing": int((~k["there_cut"]).sum()), "known_at_the_cut": int(sum(v.sum() for v in known.values())), "different_later": int(sum((k[f"{c}_cut"][v] != k[f"{c}_full"][v]).sum() for c, v in known.items()))}
    row["passes"] = all(x["same_days"] and x["largest_gap"] < 1e-6 for x in row["account"].values()) and row["labels"]["different_later"] == 0 and row["labels"]["missing"] == 0
    (out / f"gate_cut_{cut}.json").write_text(json.dumps(row))
    print(json.dumps(row))
