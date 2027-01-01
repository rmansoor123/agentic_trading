"""Wave research of Phase 4 (docs/research/2027-01-01-phase-4-rules.md, part A). No calls.
  run_phase4_waves.py targets TESTSET DATABASE OUT     what every stock did after every day, seven horizons -> OUT/targets/YEAR.parquet
  run_phase4_waves.py answers DATABASE OUT H           six questions for one holding time -> OUT/answers_H.json
  run_phase4_waves.py alike DATABASE OUT               historical analogues -> OUT/alike.json, OUT/alike.parquet
  run_phase4_waves.py detect TESTSET OUT H             found, missed, early, late -> OUT/detect_H.json
  run_phase4_waves.py others DATABASE OUT              winners against controls -> OUT/others.json
  run_phase4_waves.py stages DATABASE OUT CATEGORY     what followed each stage, and catalysts -> OUT/stages_CATEGORY.json"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.intel import answers as A, lifecycle as W, research as R  # noqa: E402
from barstore.opportunity import store  # noqa: E402

t0, what, rest = time.time(), sys.argv[1], sys.argv[2:]
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
put = lambda out, name, x: (Path(out) / name).write_text(json.dumps(x, allow_nan=False))

if what == "targets":
    from barstore.system.detectors import Data
    src, root, out = rest
    D = Data(src, start="2012-06-01")
    b = W.base(D.c, D.spy)
    say("prices")
    w, own, sd = {"open": D.o.to_numpy("float32"), "high": D.h.to_numpy("float32"), "low": D.l.to_numpy("float32")}, b["own"].to_numpy("float32"), b["sd"].to_numpy("float32")
    (Path(out) / "targets").mkdir(parents=True, exist_ok=True)
    days, cols = pd.Index(D.I), pd.Index(D.cols)
    for y in store.years(root):
        k = store.read(root, features=[], first=y, last=y)[["sid", "ticker", "date"]]
        t, j = days.get_indexer(k["date"]), cols.get_indexer(k["ticker"])
        if (t < 0).any() or (j < 0).any():
            raise SystemExit("the database holds stocks or days that the test data does not")
        x = pd.DataFrame(A.follow(w, own, sd, t, j, doubted=D.doubted, lost_at=A.unproven(D)))
        pd.concat([k[["sid", "date"]], x], axis=1).to_parquet(Path(out) / f"targets/{y}.parquet", index=False)
        say(y, len(k), {h: [round(float(x[f"{u}_{h}"].mean()), 4) for u in ("up", "dn")] for h in A.SIZES})
elif what == "answers":
    root, out, h = rest
    put(out, f"answers_{h}.json", R.one_horizon(root, out, int(h), say))
elif what == "alike":
    root, out = rest
    put(out, "alike.json", R.analogues(root, out, say))
elif what == "detect":
    src, out, h = rest
    put(out, f"detect_{h}.json", R.detection(src, int(h), say))
elif what == "others":
    root, out = rest
    put(out, "others.json", R.winners(root, out, say))
elif what == "stages":
    root, out, cat = rest
    put(out, f"stages_{cat}.json", R.stages(root, out, cat, say))
say("done")
