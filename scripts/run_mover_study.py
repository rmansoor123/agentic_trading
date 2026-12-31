"""What came before big moves (barstore/opportunity/movers.py): learns on 2014 to 2020, checks on 2021 to 2026, writes src/barstore/opportunity/movers.json and data/opportunity/episodes.parquet.
  .venv/bin/python scripts/run_mover_study.py [data/opportunity]"""
import json
import os
import sys
import time
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, os.environ.get("ENGINE_SRC") or str(Path(__file__).resolve().parents[1] / "src"))
from barstore.opportunity import movers as M, store  # noqa: E402

t0, root = time.time(), Path(sys.argv[1] if len(sys.argv) > 1 else "data/opportunity")
z = M.sample(root)
a, b = z[z["date"] < M.SPLIT].reset_index(drop=True), z[z["date"] >= M.SPLIT].reset_index(drop=True)
a = a[a["date"] < "2020-10-01"].reset_index(drop=True)                    # a 63-session outcome must be over before the check begins
learn, later = M.conditions(a), M.conditions(b)
out = {"built": store.meta(root).get("last"), "sample": {"learn": [a["date"].min(), a["date"].max(), len(a)], "check": [b["date"].min(), b["date"].max(), len(b)]},
       "base": {n: {k: float(x[k].mean()) for k in ("rise", "fall", "fast_rise", "fast_fall")} for n, x in (("learn", a), ("check", b))}, "sides": {}}
c = learn.merge(later, on=["feature", "end"], suffixes=("", "_later"), how="left")
c["held"] = (c["lean"] * c["lean_later"] > 0) & (c["ret"] * c["ret_later"] > 0)
for name, side in (("buy", 1), ("short", -1)):
    p = M.pick(learn, side)
    s = {"profile": p}
    if p:
        for when, x in (("learn", a), ("check", b)):
            s[when] = M.check(x, M.best(x, M.score(x, p)), side)
        q = b.assign(s=M.score(b, p))
        q["tenth"] = (q.groupby("date")["s"].rank(pct=True) * 10).clip(upper=9.999).fillna(-1).astype(int)
        s["tenths"] = [{"tenth": int(k) + 1, "rise": float(g["rise"].mean()), "fall": float(g["fall"].mean()), "ret": float(g["avg_63"].where(store.usable(g["state_63"])).mean())} for k, g in q[q["tenth"] >= 0].groupby("tenth")]
    out["sides"][name] = s
state = pd.cut(z["m_vix"], [0, 15, 20, 30, 200], labels=["VIX under 15", "VIX 15 to 20", "VIX 20 to 30", "VIX over 30"])
trend = z["m_spy_200"].gt(0).map({True: "S&P above its 200-day average", False: "S&P below its 200-day average"})
out["market"] = [{"state": str(k), "days": int(g["date"].nunique()), "rise": float(g["rise"].mean()), "fall": float(g["fall"].mean())} for by in (trend, state) for k, g in z.groupby(by, observed=True)]
out["conditions"] = json.loads(c.round(5).to_json(orient="records"))
Path(M.__file__).with_name("movers.json").write_text(json.dumps(out, indent=1))
M.episodes(root).to_parquet(root / "episodes.parquet", index=False)
pd.set_option("display.width", 250, "display.max_rows", 200)
print(c[["feature", "end", "rise", "fall", "lean", "lean_p", "ret", "ret_p", "lean_later", "lean_p_later", "ret_later", "ret_p_later", "held"]].sort_values("lean").round(4).to_string())
print(json.dumps(out["sides"], indent=0)); print(out["base"], out["market"], round(time.time() - t0), "s")
