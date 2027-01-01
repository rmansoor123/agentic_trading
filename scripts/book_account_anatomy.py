"""Where the Daily Book account's money came from (description after the result, not a test). No calls.
  book_account_anatomy.py TESTSET SCORES DATABASE OUT   -> OUT/book_anatomy.json: by year, by side, by kind of short, and without the best names"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.book import account as A  # noqa: E402

src, scores, root, out = sys.argv[1:5]
s = pd.read_parquet(scores)
s = s[s["date"].astype(str) >= "2014-01-02"]
short = pd.concat([pd.read_parquet(f, columns=["date", "ticker", "si"]) for f in sorted(Path(root, "features").glob("*.parquet"))]).dropna().rename(columns={"si": "share"})
M, res = A.load(src, s, short), {}
C, year = np.nan_to_num(M.close), np.array([d[:4] for d in M.days])
for v in A.VERSIONS:
    if v.name not in ("Every month, names kept", "Every week, names kept", "A 21st a day", "Every two weeks, names kept"):
        continue
    log: list = []
    d = A.run(M, v, log=log)
    L = pd.DataFrame(log, columns=["s", "j", "q", "p", "fee"])
    q = np.zeros(C.shape)
    np.add.at(q, (L["s"].to_numpy(), L["j"].to_numpy()), L["q"].to_numpy())
    paid = np.zeros(C.shape)
    np.add.at(paid, (L["s"].to_numpy(), L["j"].to_numpy()), (L["q"] * L["p"] + L["fee"]).to_numpy())
    u = q.cumsum(0)
    gone = M.last[None, :] < np.arange(len(C))[:, None] - 0                          # settled at the last price: no further gain
    gain = np.diff(u * C, axis=0, prepend=0) - paid
    gain = np.where(gone & (q == 0), 0, gain) / d["equity"].shift(1, fill_value=200_000).to_numpy()[:, None]      # as a share of the equity of the evening before
    side = np.sign(np.where(np.vstack([np.zeros((1, C.shape[1])), u[:-1]]) != 0, np.vstack([np.zeros((1, C.shape[1])), u[:-1]]), u))
    side[:, -1] = 9
    row = {"years": {}, "legs": {}, "best": {}}
    for y in np.unique(year):
        e = d["equity"][[x[:4] == y for x in d.index]]
        before = d["equity"][d.index < e.index[0]]
        row["years"][y] = round(float(e.iloc[-1] / (before.iloc[-1] if len(before) else 200_000) - 1), 4)
    for name, lo, hi in (("learn", "2014", "2021"), ("check", "2022", "2026")):
        w = (year >= lo) & (year <= hi)
        n = w.sum() / 252
        g, sd = gain[w], side[w]
        hard = (np.nan_to_num(M.short[w]) >= .15) & (sd < 0)
        thin = (np.nan_to_num(M.dollars[w]) < 20e6) & (sd < 0)
        by = pd.Series(g[:, :-1].sum(0), M.names[:-1]).sort_values()
        row["legs"][name] = {"long": round(float(g[sd == 1].sum() / n), 4), "short": round(float(g[sd == -1].sum() / n), 4), "hedge": round(float(g[sd == 9].sum() / n), 4), "shorts with 15% or more sold short": round(float(g[hard].sum() / n), 4),
                             "shorts under $20M a day": round(float(g[thin].sum() / n), 4), "share of shorts with 15% or more": round(float(hard.sum() / max((sd == -1).sum(), 1)), 4), "total": round(float(g.sum() / n), 4)}
        row["best"][name] = {"without the best 10 names": round(float((by.sum() - by.tail(10).sum()) / n), 4), "without the best 1%": round(float((by.sum() - by.tail(int((by != 0).sum() / 100)).sum()) / n), 4), "names": int((by != 0).sum()), "top": {k: round(float(x), 3) for k, x in by.tail(5).items()}, "worst": {k: round(float(x), 3) for k, x in by.head(3).items()}}
    res[v.name] = row
spy, stress = pd.Series(M.close[:, -1], M.days).pct_change().fillna(0.0), []
for v in A.VERSIONS:
    if v.name in ("Every month, names kept", "A 21st a day"):
        for rate in (.03, .10, .25, .50):                                          # what if thinly traded stocks cost this much a year to borrow
            A.BORROW_SMALL = rate
            d = A.run(M, v)
            stress.append({"version": v.name, "thin_borrow": rate} | {k: A.measure(d[(d.index >= a) & (d.index <= b)], spy) for k, a, b in (("learn", "2014", "2021-12-31"), ("check", "2022", "2099"))})
            print(v.name, rate, {k: (stress[-1][k].get("a_year"), stress[-1][k].get("low"), stress[-1][k].get("high")) for k in ("learn", "check")})
res["borrow"] = stress
Path(out, "book_anatomy.json").write_text(json.dumps(res))
