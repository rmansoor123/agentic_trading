"""The wave stage of every stock and day since 2014 (barstore/intel/lifecycle.py), next to the opportunity database and joined to it on sid and date. No calls.
  .venv/bin/python scripts/build_lifecycle.py [data/testset] [data/opportunity]"""
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, os.environ.get("ENGINE_SRC") or str(Path(__file__).resolve().parents[1] / "src"))
from barstore.intel import lifecycle as W  # noqa: E402
from barstore.opportunity import store  # noqa: E402
from barstore.system.detectors import Data  # noqa: E402

t0, src, root = time.time(), Path(sys.argv[1] if len(sys.argv) > 1 else "data/testset"), Path(sys.argv[2] if len(sys.argv) > 2 else "data/opportunity")
D = Data(str(src), start="2012-06-01")
keys = store.read(root, features=[])[["sid", "ticker", "date"]]
t, j = pd.Index(D.I).get_indexer(keys["date"]), pd.Index(D.cols).get_indexer(keys["ticker"])
if (t < 0).any() or (j < 0).any():
    raise SystemExit("the database holds stocks or days that the test data does not")
b, out = W.base(D.c, D.spy), {"sid": keys["sid"].to_numpy(), "date": keys["date"].to_numpy(), "swing": None}
out["swing"] = b["sd"].to_numpy()[t, j].astype("float32")
print("base", round(time.time() - t0), "s", flush=True)
for k in W.CATEGORIES:
    x = W.category(k, D.c, D.v, b)
    for s, n in ((1, "up"), (-1, "dn")):
        for f in ("stage", "points"):
            out[f"{k}_{n}_{f}"] = x[s][f][t, j].astype("int8")
        for f in ("size", "room"):
            out[f"{k}_{n}_{f}"] = x[s][f][t, j].astype("float32")
        out[f"{k}_{n}_level"] = (x[s]["level"] / D.c.to_numpy() - 1)[t, j].astype("float32")
        for f in ("compression", "relative", "pressure"):
            out[f"{k}_{n}_{f}"] = x[s][f][t, j]
    print(k, round(time.time() - t0), "s", flush=True)
z = pd.DataFrame(out)
tmp = root / "lifecycle_new"
tmp.mkdir(parents=True, exist_ok=True)
for y, g in z.groupby(z["date"].str[:4]):
    g.to_parquet(tmp / f"{y}.parquet", index=False)
if (root / "lifecycle").exists():
    for f in (root / "lifecycle").glob("*.parquet"):
        f.unlink()
    (root / "lifecycle").rmdir()
os.replace(tmp, root / "lifecycle")
for k in W.CATEGORIES:
    print(k, {n: dict(zip(W.STAGES, np.bincount(z[f"{k}_{n}_stage"], minlength=7).tolist())) for n in ("up", "dn")})
print(len(z), "rows", round(time.time() - t0), "s")
