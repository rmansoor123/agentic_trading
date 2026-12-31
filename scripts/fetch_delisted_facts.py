"""Industry, quarterly statements and earnings of the dead companies the tests use (data/testset/securities.parquet), most traded first. Ten calls a company.
Writes data/delisted/facts/*.json.gz (the parts of the reply that are used) and, from them, profile, quarters and earnings.parquet. Resumes where it stopped.
  .venv/bin/python scripts/fetch_delisted_facts.py --max-companies 800"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
from barstore.lab.testset import DEAD  # noqa: E402
from barstore.statements import quarters  # noqa: E402
from fetch_delisted import Pace, get  # noqa: E402

COST = 10


def collect(home: Path):
    prof, qs, es = [], [], []
    for f in sorted((home / "facts").glob("*.json.gz")):
        j, t = json.loads(gzip.decompress(f.read_bytes())), f.name[: -len(".json.gz")] + DEAD
        g = j.get("General") or {}
        prof.append({"ticker": t, "industry": g.get("Industry"), "sector": g.get("Sector"), "ended": g.get("DelistedDate")})
        qs += quarters(t, j)
        for v in ((j.get("Earnings") or {}).get("History") or {}).values():
            es.append({"ticker": t, "report_date": v.get("reportDate"), "period_end": v.get("date"), "timing": {"BeforeMarket": "before", "AfterMarket": "after"}.get(v.get("beforeAfterMarket")),
                       "actual": v.get("epsActual"), "estimate": v.get("epsEstimate")})
    pd.DataFrame(prof).to_parquet(home / "profile.parquet", index=False)
    pd.DataFrame(qs).to_parquet(home / "quarters.parquet", index=False)
    e = pd.DataFrame(es)
    e[["actual", "estimate"]] = e[["actual", "estimate"]].apply(pd.to_numeric, errors="coerce")
    e.dropna(subset=["report_date", "actual"]).to_parquet(home / "earnings.parquet", index=False)
    p = pd.DataFrame(prof)
    print(len(p), "companies,", int(p["industry"].fillna("").ne("").sum()), "with an industry,", len(qs), "quarters,", len(e), "earnings")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--data-dir", default="data")
    a.add_argument("--max-companies", type=int, default=800)
    a.add_argument("--keep-free", type=int, default=75_000)
    a = a.parse_args()
    key, home = os.environ["EODHD_API_TOKEN"], Path(a.data_dir) / "delisted"
    (home / "facts").mkdir(parents=True, exist_ok=True)
    b = pd.read_parquet(Path(a.data_dir) / "testset/bars.parquet", columns=["ticker", "date", "close", "volume"], filters=[("date", ">=", "2002-01-01")])
    b = b[b["ticker"].str.endswith(DEAD)]
    b["m"] = b["close"] * b["volume"]
    b = b[(b["m"] > 2e7) & (b["close"] > 5)]
    g = b.groupby("ticker").agg(z=("date", "max"), n=("m", "size"))
    g = g[g["n"] >= 60].assign(late=lambda x: x["z"] >= "2014").sort_values(["late", "n"], ascending=False)       # the years the baselines cover come first
    have = {f.name[: -len(".json.gz")] + DEAD for f in (home / "facts").glob("*.json.gz")}
    todo = [t[:-1] for t in g.index if t not in have]
    used = get("user", key)
    room = max(0, (used["dailyRateLimit"] - used["apiRequests"] - a.keep_free) // COST)
    now = todo[: min(room, a.max_companies)]
    print(f"{len(g)} companies, {len(have)} stored, {len(now)} now ({int(g['late'].sum())} traded in 2014 or later)", flush=True)
    pace = Pace(90)                                         # 900 calls a minute

    def one(code):
        pace.wait()
        try:
            j = get(f"fundamentals/{code}.US", key) or {}
        except RuntimeError as e:
            return str(e)
        j = {"General": {k: (j.get("General") or {}).get(k) for k in ("Name", "Industry", "Sector", "DelistedDate")}, "Financials": j.get("Financials") or {}, "Earnings": {"History": (j.get("Earnings") or {}).get("History") or {}}}
        f = home / "facts" / f"{code}.json.gz"
        f.with_suffix(".tmp").write_bytes(gzip.compress(json.dumps(j).encode()))
        f.with_suffix(".tmp").rename(f)

    with ThreadPoolExecutor(8) as pool:
        bad = [x for x in pool.map(one, now) if x]
    print(len(bad), "failed", bad[:2])
    collect(home)


if __name__ == "__main__":
    main()
