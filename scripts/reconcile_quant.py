"""Does the nightly prediction code say what the study tested? Past evenings again with scripts/precompute_quant.py tonight(), which sees nothing later, next to the study's tables. No calls.
    reconcile_quant.py TESTSET DATABASE OUT EVENING [EVENING ...]      -> OUT/reconcile_EVENING.json"""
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
from barstore.quant import factors as Q  # noqa: E402
from barstore.system.detectors import Data  # noqa: E402

src, root, out, *evenings = sys.argv[1:]
for e in evenings:
    D = Data(src, start=(pd.Timestamp(e) - pd.DateOffset(years=3)).strftime("%Y-%m-%d"), end=e)
    day = pd.read_parquet(f"{root}/features/{e[:4]}.parquet", filters=[("date", "==", e)]).set_index("ticker")
    year = lambda f, k: json.loads(Path(out, f).read_text())["models"][k][e[:4]]
    book = {"models": {str(h): {k: year(f"weights_{h}.json", k) for k in ("ridge", "rose", "move", "worst")} for h in (5, 21, 63)}, "waves": {str(h): {k: year(f"wave_weights_{h}.json", k) for k in ("up", "dn", "move")} for h in (21, 63)}}
    x = N.tonight(D, day, e, book)
    old = pd.read_parquet(f"{out}/factors/{e[:4]}.parquet", filters=[("date", "==", e)]).set_index("ticker").reindex(x.index)
    row = {"evening": e, "stocks": len(x), "scores": {}}
    near = lambda a, b: round(float((np.abs(a.to_numpy(float) - b.to_numpy(float)) < 1e-3).mean()), 4)
    for k in (*Q.FAMILIES, "equal"):
        row["scores"][k] = near(x[k], old[k])
    for h in (5, 21, 63):
        s = pd.read_parquet(f"{out}/scores_{h}.parquet", filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
        for k in ("ridge", "rose", "move", "worst"):
            row["scores"][f"{k} {h}"] = near(x[f"{k}_{h}"], s[k])
        if h > 5:
            w = pd.read_parquet(f"{out}/wave_scores_{h}.parquet", filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
            row["scores"] |= {f"wave {u} {h}": near(x[f"{u}_{h}"], w[u]) for u in ("up", "dn")}
            f = Path(out, f"steps_{h}.parquet")
            if f.exists():
                t = pd.read_parquet(f, filters=[("date", "==", e)]).set_index("sid").reindex(old["sid"])
                row["scores"] |= {f"qualified {s_} {h}": round(float((x[f"wave_{h}_{s_}"].notna().to_numpy() == t[s_].to_numpy(bool)).mean()), 4) for s_ in ("buy", "short")}
    row["least"] = min(row["scores"].values())
    Path(out, f"reconcile_{e}.json").write_text(json.dumps(row))
    print(json.dumps(row), flush=True)
