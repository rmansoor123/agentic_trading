"""Where the five frozen momentum accounts stand at the end of the past: DATA/opportunity/shadow_seed/{state,money}.parquet, seed.json. Needed once, before trade/shadow.py writes its first evening. No calls.
    seed_shadow.py DATA"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "src")]
from dataclasses import replace  # noqa: E402

import run_phase9 as R9  # noqa: E402
from barstore.book import account as A  # noqa: E402
from barstore.trade import shadow as SH  # noqa: E402

data = Path(sys.argv[1])
q, W = R9.facts(data)
M, wide, _ = R9.market(data, q, W)
pair, _ = R9.partners(data, q, W, M, wide)
assert (R9.BASE, R9.RISK, R9.INDEX) == (SH.BASE, SH.RULES["risk-constrained"][1], SH.INDEX), "the frozen rules are not those that were studied"
base = A.run(M, SH.BASE)
size = R9.dial(base)
state, money = [], []
for name, (_, v) in SH.RULES.items():
    st = {}
    d = A.run(replace(M, dial=size) if name == "volatility-adjusted" else replace(M, pair=pair) if name == "matched short" else M, v, state=st)
    off = np.array([n.endswith("~") for n in M.names]) | ~np.isfinite(M.open[-1])          # it left, or was not traded on the last day: paid out at its last price, because nothing of it can be bought at the start
    print(name, "paid out:", [M.names[j] for j in np.flatnonzero(off & ((st["units"] != 0) | (st["goal"] != 0) | (st["owner"] != 0).any(0)))])
    st["cash"] += float((st["units"][off] * M.close[-1][off]).sum(where=st["units"][off] != 0))
    st["units"][off] = st["goal"][off] = 0.0
    st["owner"][:, off] = 0.0
    s, m = SH.freeze(name, st, M, float(d["equity"].iloc[-1]))
    state.append(s)
    money.append(m | {"ret": 0.0, "borrowed": 0.0, "fees": 0.0, "paid_out": 0.0})
as_of, home = str(M.days[-1]), data / "opportunity/shadow_seed"
home.mkdir(parents=True, exist_ok=True)
for n, x in (("state", pd.concat(state, ignore_index=True)), ("money", pd.DataFrame(money))):
    x.assign(as_of=as_of).to_parquet(home / f"{n}.tmp", index=False)
    os.replace(home / f"{n}.tmp", home / f"{n}.parquet")
r = base["equity"].pct_change().tail(SH.WINDOW).tolist()
assert abs(SH.size(np.array(r)) - size[-1]) < 1e-12
(home / "seed.json").write_text(json.dumps({"as_of": as_of, "returns": r, "version": SH.VERSION}))
print(as_of, pd.DataFrame(money).round(3).to_string())
