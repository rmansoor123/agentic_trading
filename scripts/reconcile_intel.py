"""Does the evening say what the study tested? Past evenings are played again with the evening's own code, which sees nothing later, and followed by the forward journal's code; then both are laid next to the trades of the study.
    reconcile_intel.py TESTSET DATABASE TRADES OUT EVENING [EVENING ...]      -> OUT/reconcile_EVENING.json    No calls."""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.intel import forward, lifecycle as W, setups as S, tonight as N  # noqa: E402
from barstore.intel import matrix as M  # noqa: E402
from barstore.lab import execution as X  # noqa: E402
from barstore.system.detectors import Data  # noqa: E402

src, root, folder, out, *evenings = sys.argv[1:]
t0, weights, res = time.time(), N.shipped("weights.json"), N.shipped("results.json")
study = pd.concat([pd.read_parquet(f"{folder}/trades_{k}.parquet", columns=["category", "kind", "side", "exit", "ticker", "d", "exit_day", "days", "net", "ex", "cost", "how"]) for k in S.HOLD], ignore_index=True)
study = study[study["exit"] == study["kind"].map(S.MAIN).fillna("stop")].copy()
held_all = study.assign(side=np.where(study["side"] > 0, "buy", "short"))[["category", "kind", "side", "ticker", "d", "exit_day"]]
for e in evenings:
    D = Data(src, start=(pd.Timestamp(e) - pd.DateOffset(years=3)).strftime("%Y-%m-%d"), end=e)
    day = pd.read_parquet(f"{root}/features/{e[:4]}.parquet", filters=[("date", "==", e)]).set_index("ticker")
    day = day[day.index.isin(D.pos)]
    b = W.base(D.c, D.spy)
    q = N.opportunities(D, day, weights, res, b, {k: W.category(k, D.c, D.v, b) for k in W.CATEGORIES})
    raw = pd.Series(D.raw.to_numpy()[-1], D.cols)
    dv = pd.Series(D.dv.to_numpy()[-1], D.cols)
    past = (q["ticker"].map(raw)).astype(float)
    plans = [N.plan(1 if r.side == "buy" else -1, r.kind, r.category, r.close, r.level, r.swing, 0.0, None) for r in q.itertuples()]
    q = q.assign(as_of=e, shown=True, why="", close_=q["close"], stop_x=[p["stop"] / c for p, c in zip(plans, q["close"])], level_x=q["level"] / q["close"], trigger=[p["trigger"] for p in plans], valid=[p["valid"] for p in plans], hold=[p["hold"] for p in plans],
                 use_stop=[S.MAIN.get(k) != "time" for k in q["kind"]], cost=X.one_way(q["ticker"].map(day["dollars"]), q["ticker"].map(day["vol_21"])), borrow=X.borrow_rate(q["ticker"].map(day["si"]), q["ticker"].map(day["dollars"])), borrow_hard=X.borrow_hard(q["ticker"].map(day["si"]), q["ticker"].map(day["dollars"])), available="", swing=0.0, points=0, facts="", answers="", persona="", close=past)
    del D, b
    L = Data(src, start=(pd.Timestamp(e) - pd.DateOffset(years=1)).strftime("%Y-%m-%d"), end=(pd.Timestamp(e) + pd.DateOffset(months=8)).strftime("%Y-%m-%d"))
    r = forward.results(q.drop(columns=[c for c in forward.PLAN if c not in forward.KEY]), L, q[forward.PLAN])
    key = ["ticker", "category", "kind", "side"]
    a = study[study["d"] == e].merge(day[["dollars", "vol_21", "si"]].add_prefix("f_"), left_on="ticker", right_index=True)
    a = M.recost(a).assign(side=lambda x: np.where(x["side"] > 0, "buy", "short")).set_index(key)
    f = r.set_index(key)
    both = a.index.intersection(f.index)
    x, y = a.loc[both], f.loc[both]
    done = y["status"].eq("completed").to_numpy()
    gap = (x["net"].to_numpy(float) - y["net"].to_numpy(float))[done]
    gap_ex = (x["ex"].to_numpy(float) - y["ex"].to_numpy(float))[done]
    only = f.loc[f.index.difference(a.index)]
    held = held_all[(held_all["d"] < e) & (held_all["exit_day"] >= e)].set_index(key).index
    extra = only[only["status"].eq("completed") & ~only.index.isin(held)]
    row = {"evening": e, "setups": len(q), "study": len(a), "both": len(both), "missing": len(a) - len(both), "same_net": int((np.abs(gap) < 1e-4).sum()), "same_ex": int((np.abs(gap_ex) < 5e-4).sum()), "compared": int(done.sum()),
           "largest": round(float(np.nanmax(np.abs(gap))), 5) if len(gap) else None, "status": {k: int(v) for k, v in r["status"].value_counts().items()}, "study_only_status": {k: int(v) for k, v in y["status"][~done].value_counts().items()},
           "still_held_in_study": int(only.index.isin(held).sum()), "extra": len(extra), "extra_by": {k: int(v) for k, v in extra.reset_index().groupby("kind").size().items()}}
    (Path(out) / f"reconcile_{e}.json").write_text(json.dumps(row))
    print(json.dumps(row), round(time.time() - t0), "s", flush=True)
    if len(a) - len(both):
        print(a.loc[a.index.difference(f.index)].head(5).to_string())
    if (np.abs(gap) > 1e-4).any():
        print(pd.DataFrame({"study": x["net"][done], "forward": y["net"][done], "h1": x["how"][done], "h2": y["how"][done]})[np.abs(gap) > 1e-4].head(5).to_string())
    if len(extra):
        print(extra.head(5)[["status", "how", "net", "entered"]].to_string())
