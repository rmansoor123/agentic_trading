"""Does the nightly prediction code say what the study tested? Past evenings again with scripts/precompute_quant.py tonight(), which sees nothing later, next to the study's tables. No calls.
    reconcile_quant.py TESTSET DATABASE OUT PHASE6 EVENING [EVENING ...]      -> OUT/reconcile_EVENING.json
Scores: share of stocks with the same number. Qualified: share with the same answer. Lists: of the 20 best of each side, the share that is the same. Engines: share of stocks whose place differs by less than one hundredth."""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import precompute_quant as N  # noqa: E402
from barstore.alpha import engines as E  # noqa: E402
from barstore.intel import lifecycle as W  # noqa: E402
from barstore.quant import factors as Q  # noqa: E402
from barstore.system.detectors import Data  # noqa: E402

HOLDS = (5, 10, 21, 42, 63)
src, root, out, six, *evenings = sys.argv[1:]
for e in evenings:
    D = Data(src, start=(pd.Timestamp(e) - pd.DateOffset(years=3)).strftime("%Y-%m-%d"), end=e)
    day = pd.read_parquet(f"{root}/features/{e[:4]}.parquet", filters=[("date", "==", e)]).set_index("ticker")
    year = lambda f, k: json.loads(Path(out, f).read_text())["models"][k][e[:4]]
    book = {"models": {str(h): {k: year(f"weights_{h}.json", k) for k in ("ridge", "logit", "rose", "move", "worst")} for h in HOLDS}, "waves": {str(h): {k: year(f"wave_weights_{h}.json", k) for k in ("up", "dn", "move")} for h in HOLDS}}
    x = N.tonight(D, day, e, book)
    old = pd.read_parquet(f"{out}/factors/{e[:4]}.parquet", filters=[("date", "==", e)]).set_index("ticker").reindex(x.index)
    row = {"evening": e, "stocks": len(x), "scores": {}}
    near = lambda a, b: round(float((np.abs(a.to_numpy(float) - b.to_numpy(float)) < 1e-3).mean()), 4)
    for k in (*Q.FAMILIES, "equal"):
        row["scores"][k] = near(x[k], old[k])
    for h in HOLDS:
        s = pd.read_parquet(f"{out}/scores_{h}.parquet", filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
        for k in ("ridge", "logit", "rose", "move", "worst"):
            row["scores"][f"{k} {h}"] = near(x[f"{k}_{h}"], s[k])
        for k in ("ridge", "logit"):
            row["scores"] |= {f"list {k} {h} {w_}": round(len(set(x[f"{k}_{h}"].mul(g).reset_index(drop=True).nlargest(20).index) & set(s[k].reset_index(drop=True).astype(float).mul(g).nlargest(20).index)) / 20, 4) for w_, g in (("buy", 1), ("short", -1))}
        w = pd.read_parquet(f"{out}/wave_scores_{h}.parquet", filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
        row["scores"] |= {f"wave {u} {h}": near(x[f"{u}_{h}"], w[u]) for u in ("up", "dn")}
        f = Path(out, f"steps_{h}.parquet")
        if f.exists():
            t = pd.read_parquet(f, filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
            row["scores"] |= {f"qualified {s_} {h}": round(float((x[f"wave_{h}_{s_}"].notna().to_numpy() == t[s_].to_numpy(bool)).mean()), 4) for s_ in ("buy", "short")}
    b = W.base(D.c, D.spy)
    got, _, known = E.run(D, b)
    j = np.array([D.pos[t] for t in x.index])
    new = E.table(got, np.full(len(j), D.T - 1), j)
    was = pd.read_parquet(f"{six}/engines/{e[:4]}.parquet", filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
    for k in E.NAMES:
        a_, b_ = new[f"{k}_dir"].fillna(0).to_numpy(float), was[f"{k}_dir"].fillna(0).to_numpy(float)
        row["scores"][f"engine {k}"] = round(float((np.abs(a_ - b_) < .01).mean()), 4)
        row["scores"][f"engine {k} strong"] = round(float(((a_ >= E.STRONG) == (b_ >= E.STRONG)).mean()), 4)
        row["scores"][f"engine {k} run"] = round(float((new[f"{k}_run"].to_numpy() == was[f"{k}_run"].to_numpy()).mean()), 4)
    row["least"] = min(row["scores"].values())
    Path(out, f"reconcile_{e}.json").write_text(json.dumps(row))
    print(json.dumps(row), flush=True)
