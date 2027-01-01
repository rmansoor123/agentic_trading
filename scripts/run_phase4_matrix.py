"""Conditional strategy intelligence of Phase 4 (docs/research/2027-01-01-phase-4-rules.md, part B). No calls.
  run_phase4_matrix.py facts TESTSET DATABASE OUT        conditions of every stock and day -> OUT/conditions/YEAR.parquet, OUT/high.json
  run_phase4_matrix.py places DATABASE OUT               the six answers for every stock and day -> OUT/places/YEAR.parquet
  run_phase4_matrix.py trades LAB OUT                    every finished trade with its conditions -> OUT/trades.parquet
  run_phase4_matrix.py cells OUT PART OF                 the matrix and what luck would find, in parts -> OUT/cells_PART.json
  run_phase4_matrix.py rest DATABASE OUT                 hypotheses, rankers -> OUT/rest.json
  run_phase4_matrix.py pairs OUT                         which rules repeat, fit or contradict each other -> OUT/pairs.json
  run_phase4_matrix.py report OUT                        -> OUT/matrix.json"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.intel import answers as A, matrix as M, setups as S  # noqa: E402
from barstore.opportunity import store  # noqa: E402

t0, what, rest, SHUFFLES = time.time(), sys.argv[1], sys.argv[2:], 5
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)

if what == "facts":
    src, root, out = rest
    g = M.groups(src)
    say("groups", len(g))
    (Path(out) / "conditions").mkdir(parents=True, exist_ok=True)
    vol = []
    for y in store.years(root):
        f = store.read(root, features=M.FACTS, first=y, last=y)
        M.conditions(f, g).to_parquet(Path(out) / f"conditions/{y}.parquet", index=False)
        vol.append(f.drop_duplicates("date")[["date", "m_vol"]])
    v = pd.concat(vol).sort_values("date")
    top = float(v.loc[v["date"] < M.SPLIT, "m_vol"].quantile(2 / 3))
    (Path(out) / "high.json").write_text(json.dumps({"from": top, "days": v.loc[v["m_vol"] >= top, "date"].tolist()}))
    g.to_parquet(Path(out) / "groups.parquet", index=False)
elif what == "places":
    root, out = rest
    book = {"horizons": {h: json.loads((Path(out) / f"answers_{h}.json").read_text()) for h in ("5", "21", "63", "126")}}
    (Path(out) / "places").mkdir(parents=True, exist_ok=True)
    for y in store.years(root):
        M.places(root, out, y, book).to_parquet(Path(out) / f"places/{y}.parquet", index=False)
        say(y)
elif what == "trades":
    lab, out = rest
    facts = pd.concat([pd.read_parquet(f) for f in sorted((Path(out) / "conditions").glob("*.parquet"))], ignore_index=True)
    files = [f"{lab}/phase1/base_batch_{k}.parquet" for k in ("events", "price", "monthly")]
    M.trades(files, f"{lab}/phase3", facts, hard=True).query("side < 0")[["rule", "hold", "d", "end", "net", "ex"]].to_parquet(Path(out) / "trades_hard.parquet", index=False)
    z = M.trades(files, f"{lab}/phase3", facts)
    z.astype({"rule": "category", "ticker": "category"}).to_parquet(Path(out) / "trades.parquet", index=False)
    say(len(z), "trades of", z["rule"].nunique(), "rules")
elif what == "cells":
    out, part, of = rest[0], int(rest[1]), int(rest[2])
    names = sorted(pd.read_parquet(Path(out) / "trades.parquet", columns=["rule"])["rule"].astype(str).unique())[part::of]
    z = pd.read_parquet(Path(out) / "trades.parquet", columns=["rule", "hold", "d", "end", "net", "ex", *M.AXES], filters=[("rule", "in", names)]).astype({"rule": str})
    cells = M.matrix(z, None)
    say(part, len(cells), "cells")
    luck = [M.by_luck(z, k) for k in range(SHUFFLES)]
    (Path(out) / f"cells_{part}.json").write_text(json.dumps({"cells": cells, "luck": luck}, allow_nan=False))
elif what == "rest":
    root, out = rest
    z = pd.read_parquet(Path(out) / "trades.parquet").astype({"rule": str, "ticker": str})
    rules = z[z["category"].isna()][["rule", "ticker", "d", "side", "ex", "net", "hold"]]
    days = {d: i for i, d in enumerate(np.sort(pd.concat([pd.read_parquet(f, columns=["date"]).drop_duplicates() for f in sorted((Path(out) / "conditions").glob("*.parquet"))])["date"].unique()))}
    s = rules.assign(t=rules["d"].map(days))[["rule", "side", "ticker", "t"]]                     # a strategy counts as naming a stock for five sessions, as on the page
    s = pd.concat([s.assign(t=s["t"] + k) for k in range(5)]).drop_duplicates().groupby(["side", "ticker", "t"]).size().rename("agree").reset_index()
    q = z[z["category"].notna()].copy()
    q["t"] = q["d"].map(days)
    q = q.merge(s, on=["side", "ticker", "t"], how="left", validate="many_to_one").reset_index(drop=True)
    q["agree"] = q["agree"].fillna(0)
    say("trades", len(q))
    high = json.loads((Path(out) / "high.json").read_text())
    res = {"hypotheses": M.hypotheses(q, pd.Series(True, high["days"])), "high_from": high["from"]}
    say([(r["n"], r["supported"]) for r in res["hypotheses"]])
    p = pd.concat([pd.read_parquet(f) for f in sorted((Path(out) / "places").glob("*.parquet"))], ignore_index=True).rename(columns={"date": "d"})
    res["rankers"] = {}
    for name, h in S.HOLD.items():
        w = pd.read_parquet(Path(out) / f"candidates_{name}.parquet")
        w = w.assign(t=w["d"].map(days)).merge(s, on=["side", "ticker", "t"], how="left", validate="many_to_one")
        w["agree"] = w["agree"].fillna(0)
        w = w.merge(p[["ticker", "d", *[f"{k}_{h}" for k in A.QUESTIONS]]], on=["ticker", "d"], how="left", validate="many_to_one").reset_index(drop=True)
        for side, u in (("buy", 1), ("short", -1)):
            x = w[w["side"] == u].reset_index(drop=True)
            hurt, wait = ("fall", "dip") if u > 0 else ("rise", "pop")
            x = x.assign(chance=np.random.default_rng(h).random(len(x)), momentum=u * x["f_r_126"], calm=-x["f_vol_21"], reversal=-u * x["f_r_5"], liquid=x["f_dollars"], **{"phase 3 rank": x["rank"]}, strategies=x["agree"], **{"wave potential": x[f"potential_{h}"]},
                         **{"wave direction": u * x[f"direction_{h}"], "wave size": x[f"magnitude_{h}"], "wave speed": -x[f"duration_{h}"], "good entry": -x[f"{wait}_{h}"], "small fall": -x[f"{hurt}_{h}"]}, market=u * x["alignment"] * u)
            parts = ["wave potential", "wave direction", "wave size", "wave speed", "good entry", "small fall", "strategies", "market"]
            res["rankers"][f"{name} {side}"] = M.rankers(x, ["chance", "momentum", "calm", "reversal", "liquid", "phase 3 rank", *parts], h, parts)
        say("rankers", name)
    (Path(out) / "rest.json").write_text(json.dumps(res, allow_nan=False))
elif what == "pairs":
    out = Path(rest[0])
    z = pd.read_parquet(out / "trades.parquet", columns=["rule", "ticker", "d", "side", "ex", "net", "hold"]).astype({"rule": str, "ticker": str})
    (out / "pairs.json").write_text(json.dumps(M.together(z), allow_nan=False))
else:
    out = Path(rest[0])
    parts = [json.loads(f.read_text()) for f in sorted(out.glob("cells_*.json"))]
    cells = [c for p in parts for c in p["cells"]]
    sums = M.confirm(cells)
    luck = np.sum([p["luck"] for p in parts], axis=0).tolist()
    r = json.loads((out / "rest.json").read_text()) | {"pairs": json.loads((out / "pairs.json").read_text())}
    (out / "matrix.json").write_text(json.dumps({"summary": sums | {"cells": sum(c["axis"] != "all" for c in cells), "judged": sum(c["axis"] != "all" and c["label"] != "few" for c in cells), "by_luck": luck}, "cells": cells, **r}, allow_nan=False))
    print(json.dumps(sums), "by luck", luck)
say("done")
