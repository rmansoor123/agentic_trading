"""Phase 5.1: what the repairs of the accounts change in the past (docs/research/2027-01-01-phase-5-1-and-6-rules.md, part A). No calls.
  run_phase51.py TESTSET DATABASE QUANT OUT [START OF A NAME]     -> OUT/accounts51.json; with a name: only those, into accounts51_NAME.json
Waves: `old` is the way of Phase 5 (one order made of both, shorts filled from stocks found upwards), `new` is two orders. Every account with and without the limits."""
import json
import multiprocessing as mp
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.book import account as A  # noqa: E402
from barstore.quant import factors as Q, study as Y  # noqa: E402

t0 = time.time()
src, root, quant, out, *only = sys.argv[1:]
years = [f for f in sorted(Path(quant, "factors").glob("*.parquet")) if int(f.stem) >= 2017]
p = pd.concat([pd.read_parquet(f, columns=["sid", "ticker", "date", "sector", "beta", *Q.FAMILIES, "equal"]) for f in years], ignore_index=True)
short = pd.concat([pd.read_parquet(f, columns=["date", "ticker", "si"]) for f in sorted(Path(root, "features").glob("*.parquet")) if int(f.stem) >= 2016]).dropna().rename(columns={"si": "share"})
base = A.load(src, p[["ticker", "date", "beta"]].assign(sector="all", group=p["sector"].astype(str), score=p["equal"]), short)
days, names = pd.Index(base.days), pd.Index(base.names[:-1])
t, j = days.get_indexer(p["date"]), names.get_indexer(p["ticker"])
good = (t >= 0) & (j >= 0)
plan = {}
for k, v in Q.FAMILIES.items():
    plan[f"{k} {v[2]}"] = (p[k].to_numpy("float32"), None, v[2])
for h in (5, 10, 21, 42, 63):
    s = pd.read_parquet(Path(quant) / f"scores_{h}.parquet", columns=["sid", "date", "ridge", "logit"])
    w, q = pd.read_parquet(Path(quant) / f"wave_scores_{h}.parquet"), pd.read_parquet(Path(quant) / f"steps_{h}.parquet")
    for x in (s, w, q):
        if not (x["sid"].equals(p["sid"]) and x["date"].equals(p["date"])):
            raise SystemExit("tables are not in the same order")
    plan |= {f"ridge {h}": (s["ridge"].to_numpy("float32"), None, h), f"logit {h}": (s["logit"].to_numpy("float32"), None, h), f"equal {h}": (p["equal"].to_numpy("float32"), None, h)}
    lean = (w["up"] - w["dn"]).to_numpy("float32")
    up, dn = np.where(q["buy"], lean, np.nan), np.where(q["short"], -lean, np.nan)
    plan[f"waves new {h}"] = (up, dn, h)
    plan[f"waves old {h}"] = (np.where(np.isfinite(up), 1 + up, -1 - dn), None, h)
spy = pd.Series(base.close[:, -1], days).pct_change().fillna(0.0)
print("prices", base.close.shape, f"{time.time() - t0:.0f} s", flush=True)


def job(a):
    name, side, limited = a
    up, dn, h = plan[name]

    def wide(v):
        m = np.full(base.score.shape, np.nan, "float32")
        m[t[good], j[good]] = v[good]
        return m
    M, log = A.replace(base, score=wide(up), down=None if dn is None else wide(dn)), []
    d = A.run(M, A.Version(name, parts=h, both=side == "both", names=50, least=1, distinct=True, limits=A.Limits() if limited else None), log=log)
    r = {"score": name, "h": h, "side": side, "limits": limited, **{k: A.measure(d[(d.index >= a_) & (d.index <= b_)], spy) for k, a_, b_ in Y.PERIODS}}
    r |= {"top_name": round(float(d["largest"].max()), 4), "top_sector": round(float(d["sector"].max()), 4), "longs": round(float(d["longs"].mean()), 1), "shorts": round(float(d["shorts"].mean()), 1)}
    if name.startswith("waves") and side == "both" and not limited:                 # new shorts in stocks that were found upwards and not downwards
        q = pd.DataFrame(log, columns=["s", "k", "units", "price", "cost"])
        q["after"] = q.groupby("k")["units"].cumsum()                             # a sale that leaves a short position, not one that ends a purchase
        q = q[(q["units"] < 0) & (q["after"] < -1e-9) & (q["k"] < len(names)) & (q["s"] > 0)]
        u, n = wide(plan[f"waves new {h}"][0]), wide(plan[f"waves new {h}"][1])
        opened = np.isfinite(n[q["s"] - 1, q["k"]]) | np.isfinite(u[q["s"] - 1, q["k"]])
        r["shorts_found_upwards"] = round(float((np.isfinite(u[q["s"] - 1, q["k"]]) & ~np.isfinite(n[q["s"] - 1, q["k"]]))[opened].mean()), 4)
    return r


jobs = [(n, s, lim) for n in plan for s in ("both", "buys") for lim in (False, True) if not only or n.startswith(only[0]) and s == "both"]
with mp.get_context("fork").Pool(5) as pool:
    res = list(pool.imap_unordered(job, jobs))
Path(out, f"accounts51{'_' + only[0] if only else ''}.json").write_text(json.dumps(res, allow_nan=False))
g = lambda x: "wiped" if x.get("a_year") is None or x["a_year"] < -.9 else f'{100 * x["a_year"]:+.1f}'
for r in sorted(res, key=lambda r: (r["score"], r["side"], r["limits"])):
    print(f'{r["score"]:15s} {r["side"]:4s} limits {int(r["limits"])} | {g(r["early"])} {g(r["late"])} sharpe {r["early"].get("sharpe")} {r["late"].get("sharpe")} fall {r["late"].get("worst_fall")} | top {r["top_name"]} sector {r["top_sector"]} L{r["longs"]} S{r["shorts"]}', r.get("shorts_found_upwards", ""))
print(f"done {time.time() - t0:.0f} s")
