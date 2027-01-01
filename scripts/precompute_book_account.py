"""Nightly, after the Daily Book: the forward paper account of the Daily Book. No API calls.

Every evening's scores are kept before the next open (data/book/scores_live.parquet). This plays the version that was chosen on 2014 to 2021 (src/barstore/book/account.json) from the first kept evening to today,
with the study's own simulator, costs and limits, next to the same account without costs, the S&P fund and the average stock -> data/book/account_live.json.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_book_account.py"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from barstore.book import account as A  # noqa: E402


def run(data_dir: str) -> dict | None:
    t0, home = time.time(), Path(data_dir, "book")
    f, study = home / "scores_live.parquet", ROOT / "src/barstore/book/account.json"
    if not f.exists() or not study.exists():
        print("no kept scores yet" if study.exists() else "no study of the account yet")
        return None
    s = pd.read_parquet(f)
    chosen = json.loads(study.read_text())["chosen"]
    v = next(x for x in A.VERSIONS if x.name == chosen)
    M = A.load(data_dir, s)                                          # short interest is left unknown: borrowing at the usual and the small-stock rate
    spy = pd.Series(M.close[:, -1], M.days)
    c = pd.DataFrame(M.close[:, :-1], M.days)
    avg = (1 + c.pct_change(fill_method=None).where(pd.DataFrame(np.isfinite(M.score), M.days).shift(1, fill_value=False)).mean(axis=1).fillna(0.0)).cumprod()
    log: list = []
    net, gross, buys = A.run(M, v, log=log), A.run(M, v, times=0.0), A.run(M, A.replace(v, both=False))
    at = net.index
    last, units = len(M.days) - 1, {}
    for _, k, q, _, _ in log:
        units[k] = units.get(k, 0.0) + q
    held = sorted(({"ticker": str(M.names[k]), "side": "buy" if u > 0 else "short", "shares": int(round(abs(u) * M.close[last, k] / M.raw[last, k])), "value": round(abs(u) * M.close[last, k])} for k, u in units.items() if abs(u) * M.close[last, k] > 1), key=lambda r: (r["side"], -r["value"]))
    row = net.iloc[-1]
    out = {"version": chosen, "start": str(at[0]), "as_of": str(at[-1]), "evenings": int(s["date"].nunique()), "equity": round(float(row["equity"]), 2), "begin": 200_000,
           "curve": [{"d": d, "net": round(float(a), 2), "gross": round(float(g), 2), "buys": round(float(b), 2), "spy": round(float(200_000 * p / spy[at[0]]), 2), "average": round(float(200_000 * q / avg[at[0]]), 2)}
                     for d, a, g, b, p, q in zip(at, net["equity"], gross["equity"], buys["equity"], spy[at], avg[at])],
           "fees": round(float(net["fees"].sum()), 2), "borrowed": round(float(net["borrowed"].sum()), 2), "traded": round(float(net["traded"].sum())), "held": held}
    tmp = home / "account_live.json.tmp"
    tmp.write_text(json.dumps(out, allow_nan=False))
    tmp.replace(home / "account_live.json")
    print(f"Daily Book account {out['as_of']}: {out['evenings']} evenings, {len(held)} positions, ${out['equity']:,.0f}; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", str(ROOT / "data")))
