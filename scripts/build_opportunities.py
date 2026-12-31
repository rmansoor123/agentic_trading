"""The historical opportunity database: what was known about every tradable stock on every day since 2014, and what happened over the next 1 to 252 sessions.
  .venv/bin/python scripts/build_opportunities.py [data/testset] [data/opportunity]
2003 to 2013 is left out on purpose: those years are kept back for one last test of rules that are finished (lab/experiments.py)."""
import json
import multiprocessing as mp
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, os.environ.get("ENGINE_SRC") or str(Path(__file__).resolve().parents[1] / "src"))
from barstore.lab import doubts as Q, endings as N  # noqa: E402
from barstore.opportunity import features as F, outcomes as O, store as S  # noqa: E402
from barstore.system.detectors import Data  # noqa: E402

WORKERS = 5                                            # each holds a year of rows; the prices are shared
src, out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/testset"), Path(sys.argv[2] if len(sys.argv) > 2 else "data/opportunity")
G: dict = {}


def year(y: str) -> dict:
    k = np.flatnonzero(G["year"] == y)
    t, j = G["t"][k], G["j"][k]
    r = O.follow(G["w"], t, j, G["spy"], G["doubt"], G["unproven"], lost=G["lost"])
    O.against(r, t, {"avg": (np.zeros(len(t), np.int32), 50), "sec": (G["sector"][j], 10), "ind": (G["industry"][j], 5)})
    x = pd.DataFrame(r)
    x.insert(0, "date", G["day"][t]); x.insert(0, "ticker", G["cols"][j]); x.insert(0, "sid", G["sid"][j])
    x.to_parquet(tmp / f"outcomes/{y}.parquet", index=False)
    return {"year": y, "rows": len(x), "stocks": int(x["ticker"].nunique()), "gone": int(x.loc[x["ticker"].str.endswith("~"), "ticker"].nunique()),
            "states": {str(h): np.bincount(x[f"state_{h}"], minlength=len(O.STATES)).tolist() for h in O.HORIZONS}}


if __name__ == "__main__":
    t0 = time.time()
    tmp = out.with_name(out.name + "_new")
    for k in ("features", "outcomes"):
        (tmp / k).mkdir(parents=True, exist_ok=True)
    D = Data(str(src))
    a, t, j = F.table(D)
    print("features", a.shape, round(time.time() - t0), "s")
    first = pd.read_parquet(src / "securities.parquet", columns=["ticker", "first_date"]).drop_duplicates("ticker").set_index("ticker")["first_date"]
    sid = np.array([S.sid(k, first[k]) for k in D.cols], object)
    if len(set(sid)) != len(sid):
        raise SystemExit(f"two securities with one sid: {pd.Series(sid)[pd.Series(sid).duplicated(keep=False)].tolist()}")
    a.insert(0, "sid", sid[j])
    code = lambda x: pd.factorize(np.where(np.isin(x, ("", "Unknown")), None, x))[0]
    z = pd.read_parquet(src / "doubts.parquet") if (src / "doubts.parquet").exists() else Q.find(D, src)
    flag = {k: np.zeros((D.T, D.N), bool) for k in ("doubt", "unproven")}
    at = pd.Index(D.I).get_indexer(z["date"])
    fine = (at >= 0) & z["ticker"].isin(D.pos).to_numpy()
    for name, kinds in (("doubt", ("split", "unexplained")), ("unproven", ("gap",))):
        m = fine & z["kind"].isin(kinds).to_numpy()
        flag[name][at[m], z.loc[m, "ticker"].map(D.pos).to_numpy()] = True
    o = D.o.to_numpy()
    G.update(w={"open": o, "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy(), "later": O.next_open(o)}, t=t, j=j, day=np.array(D.I, object), cols=np.array(D.cols, object), sid=sid, lost=N.lost(src, D.cols),
             spy={k: D.spy_bars[k][:, 0] for k in ("open", "close")}, sector=code(D.ind_sector), industry=code(D.ind), year=a["date"].str[:4].to_numpy(), **flag)
    for y, x in a.groupby(a["date"].str[:4]):
        x.to_parquet(tmp / f"features/{y}.parquet", index=False)
    ys = sorted(set(G["year"]), reverse=True)
    shares = {k: float(a[k].notna().mean()) for k in F.WHAT}
    dead = a["ticker"].str.endswith("~")
    gone = {k: float(a.loc[dead, k].notna().mean()) for k in F.WHAT}
    held = pd.DataFrame({"Industry": a["industry"].notna() & a["industry"].ne(""), "Statements": a["sales_g"].notna(), "Earnings dates": a["e_age"].notna(), "Short interest": a["si"].notna()})
    held = held.groupby([a["date"].str[:4], dead]).mean()
    by_year = [{"what": k, "year": y, "gone": bool(g), "share": round(float(v), 3)} for (y, g), r in held.iterrows() for k, v in r.items()]
    del a
    with mp.get_context("fork").Pool(WORKERS) as p:
        rows = sorted(p.imap_unordered(year, ys, chunksize=1), key=lambda r: r["year"])
    (tmp / "meta.json").write_text(json.dumps({"built": time.strftime("%Y-%m-%d %H:%M"), "last": D.I[-1], "first": "2014-01-01", "rows": sum(r["rows"] for r in rows), "years": rows, "known": shares, "known_gone": gone, "known_by_year": by_year,
                                               "endings": pd.read_parquet(src / "endings.parquet")["kind"].value_counts().to_dict() if (src / "endings.parquet").exists() else {}, "doubts": {k: int(v) for k, v in z["kind"].value_counts().items()}}))
    for y in ys:                                                              # read back: every feature row finds its own outcome
        S.join(*(pd.read_parquet(tmp / f"{k}/{y}.parquet", columns=S.KEYS) for k in ("features", "outcomes")))
    old = out.with_name(out.name + "_old")
    if out.exists():
        for f in ("features", "outcomes", "meta.json"):                       # the journal and the daily snapshots live in the same folder and are never touched
            old.mkdir(exist_ok=True)
            if (out / f).exists():
                os.replace(out / f, old / f)
    out.mkdir(exist_ok=True)
    for f in ("features", "outcomes", "meta.json"):
        os.replace(tmp / f, out / f)
    tmp.rmdir()
    if old.exists():
        import shutil
        shutil.rmtree(old)                                                    # only the tables just replaced
    print(sum(r["rows"] for r in rows), "rows", round(time.time() - t0), "s")
