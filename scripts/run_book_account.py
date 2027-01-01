"""The Daily Book as an account, 2014 to 2026 (docs/research/2027-01-01-phase-4-rules.md, part C). No calls.
  run_book_account.py TESTSET SCORES DATABASE OUT      -> OUT/book_accounts.json and OUT/book_curves.parquet
Everything runs from one load of the prices, in parallel processes that share it."""
import json
import multiprocessing as mp
import sys
import time
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.book import account as A  # noqa: E402

t0, CUT, PERIODS = time.time(), "2022-01-01", (("learn", "2014-01-01", "2021-12-31"), ("check", "2022-01-01", "2099-01-01"), ("all", "2014-01-01", "2099-01-01"))
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
M = spy = avg = None


def job(a):
    """(key, version, options) -> (key, measures of each period, daily curve)"""
    key, v, o = a
    m = A.shuffled(M, o["seed"]) if "seed" in o else M
    d = A.run(m, v, times=o.get("times", 1.0), delay=o.get("delay", 0), equity=o.get("equity", 200_000.0), hard=o.get("hard", False), lost_worth=o.get("lost_worth", 1.0))
    out = {}
    for name, lo, hi in PERIODS:
        out[name] = A.measure(d[(d.index >= lo) & (d.index <= hi)], spy, avg)
    return key, out, d


def gross(d):
    return d


if __name__ == "__main__":
    src, scores, root, out = sys.argv[1:5]
    s = pd.read_parquet(scores)
    s = s[s["date"].astype(str) >= "2014-01-02"]
    short = pd.concat([pd.read_parquet(f, columns=["date", "ticker", "si"]) for f in sorted(Path(root, "features").glob("*.parquet"))]).dropna().rename(columns={"si": "share"})
    M = A.load(src, s, short)
    say("loaded", M.close.shape)
    day = pd.Index(M.days)
    spy = pd.Series(M.close[:, -1], day).pct_change().fillna(0.0)
    c = pd.DataFrame(M.close[:, :-1], day)
    r = c.pct_change(fill_method=None)
    avg = r.where(pd.DataFrame(np.isfinite(M.score), day).shift(1).fillna(False).astype(bool)).mean(axis=1).fillna(0.0)
    both, buys = A.VERSIONS, [replace(v, both=False) for v in A.VERSIONS]
    jobs = [((v.name, "both" if v.both else "buys", "net"), v, {}) for v in [*both, *buys]] + [((v.name, "both" if v.both else "buys", "gross"), v, {"times": 0.0}) for v in [*both, *buys]]
    jobs += [((v.name, "both", k), v, o) for v in both for k, o in (("costs x2", {"times": 2.0}), ("costs x0.5", {"times": .5}), ("one day later", {"delay": 1}), ("hard borrowing", {"hard": True}))]
    jobs += [((v.name, "both", f"random {n}"), v, {"seed": n}) for v in (both[0], both[5], both[7]) for n in range(1, 6)]
    with mp.get_context("fork").Pool(5) as pool:
        done = []
        for x in pool.imap_unordered(job, jobs):
            done.append(x)
            if len(done) % 20 == 0:
                say(len(done), "of", len(jobs))
    res = [{"version": k[0], "side": k[1], "run": k[2], **p} for k, p, _ in done]
    net = {r["version"]: r for r in res if r["side"] == "both" and r["run"] == "net"}
    chosen = max(net, key=lambda k: net[k]["learn"]["sharpe"])
    more = [((chosen, "both", k), next(v for v in both if v.name == chosen), o) for k, o in (("costs x3", {"times": 3.0}), ("two days later", {"delay": 2}), ("$50,000", {"equity": 50_000.0}), ("$1,000,000", {"equity": 1e6}), ("unproven endings worth nothing", {"lost_worth": 0.0}))]
    with mp.get_context("fork").Pool(4) as pool:
        extra = pool.map(job, more)
    res += [{"version": k[0], "side": k[1], "run": k[2], **p} for k, p, _ in extra]
    Path(out, "book_accounts.json").write_text(json.dumps({"chosen": chosen, "equity": 200_000, "first": M.days[0], "last": M.days[-1], "cut": CUT, "names": int(M.score.shape[1]), "runs": res}, allow_nan=False))
    keep = [d.reset_index().assign(version=k[0], side=k[1], run=k[2]) for k, _, d in done if k[2] in ("net", "gross")]
    pd.concat(keep, ignore_index=True).to_parquet(Path(out, "book_curves.parquet"), index=False)
    pd.DataFrame({"date": M.days, "spy": spy.to_numpy(), "average": avg.to_numpy()}).to_parquet(Path(out, "book_rivals.parquet"), index=False)
    say("done, chosen:", chosen)
