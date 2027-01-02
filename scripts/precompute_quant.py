"""The prediction layer, every evening after the opportunities. No API calls. Files: src/barstore/quant/forward.py.
  data/opportunity/quant/scores/DAY.parquet, scores_add/DAY.parquet (columns added later, still before the open), picks.parquet, results.parquet, bench.parquet, evenings.jsonl, accounts.parquet     the forward test
  data/opportunity/quant.json                                                                                 the page: tonight's best of each horizon and side, what each score was worth, the test so far

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_quant.py"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from barstore import plan as P  # noqa: E402
from barstore.book import account as B  # noqa: E402
from barstore.intel import answers as A, forward as J, lifecycle as W  # noqa: E402
from barstore.lab import doubts, execution as X  # noqa: E402
from barstore.opportunity import features as OF  # noqa: E402
from barstore.quant import factors as Q, forward as F, waves as V  # noqa: E402
from precompute_journal import clean, evening  # noqa: E402

LIFE = sorted({*V.LIFE, *A.EXTRA})


def save(x: pd.DataFrame, path: Path) -> None:
    x.to_parquet(str(path) + ".tmp", index=False)
    os.replace(str(path) + ".tmp", path)


def kept(home: Path, day: str) -> pd.DataFrame:
    """The scores written down for an evening, with those added to it before its open."""
    x, more = pd.read_parquet(home / f"scores/{day}.parquet").set_index("ticker"), home / f"scores_add/{day}.parquet"
    return x.join(pd.read_parquet(more).set_index("ticker")) if more.exists() else x


def tonight(D, day: pd.DataFrame, as_of: str, book: dict) -> pd.DataFrame:
    """Every score of every stock at the close of the last session of D."""
    b = W.base(D.c, D.spy)
    own = {k: v.iloc[-1] for k, v in Q.residuals(D, b).items()}
    waves = {k: W.category(k, D.c, D.v, b) for k in W.CATEGORIES}
    col = pd.Index(D.cols)
    at = col.get_indexer(day.index)
    life = lambda back, want: pd.DataFrame({c: waves[c.split("_")[0]][1 if "_up_" in c else -1][c.split("_")[2]][-1 - back, at] for c in want}, day.index)
    c = D.c.iloc[-25:]
    high, low = (c == c.rolling(20).max()).iloc[-V.RECENT:], (c == c.rolling(20).min()).iloc[-V.RECENT:]
    new = lambda back: pd.Series(high.iloc[-1 - back].to_numpy(int) - low.iloc[-1 - back].to_numpy(int), D.cols).reindex(day.index)
    seen = pd.DataFrame(False, day.index, ["buy", "short"])
    could = (OF.eligible(D) & D.o.notna()).iloc[-V.RECENT:]                 # the study has a stock only on days on which it could be traded
    for back in range(1, V.RECENT):
        z = life(back, V.LIFE).assign(d_20=0.0, vol_21=1.0, r20=new(back))
        for side, word in ((1, "buy"), (-1, "short")):
            seen[word] |= V.steps(z, side, np.arange(len(z)), np.zeros(len(z), int), np.ones(len(z)))["discovery"] & could.iloc[-1 - back].reindex(day.index, fill_value=False).to_numpy(bool)
    return F.scores(day, pd.DataFrame(own).reindex(day.index), life(0, LIFE), new(0), seen, as_of, book)


def accounts(data_dir: str, home: Path, book: dict, stamp: str) -> dict:
    """Each score at each horizon as an account of $200,000 since the first evening: the study's own simulator, costs and limits. Worked out again every evening from the scores that were written down before each open, so a later change
    of a model changes nothing in the past; a later change of a price or of the simulator can. What each day was worth when it was first worked out is kept next to it (F.first_written)."""
    parts = [kept(home, f.stem).reset_index().assign(date=f.stem) for f in sorted((home / "scores").glob("*.parquet"))]
    s = pd.concat(parts, ignore_index=True)
    if s["date"].nunique() < 2:
        return {}
    short = s[["date", "ticker", "si"]].rename(columns={"si": "share"}).dropna()
    M = B.load(data_dir, s[["ticker", "date", "beta"]].assign(sector="all", group=s["sector"].fillna("Unknown"), score=s["equal"]), short)
    days, names = pd.Index(M.days), pd.Index(M.names[:-1])
    t, j = days.get_indexer(s["date"]), names.get_indexer(s["ticker"])
    good = (t >= 0) & (j >= 0)
    out = {}
    for score in F.WORDS:
        for h in F.HOLDS:
            if F.column(score, h, 1)[0] not in s:
                continue

            def wide(v):
                m = np.full(M.score.shape, np.nan, "float32")
                m[t[good], j[good]] = v.to_numpy("float32")[good]
                return m
            up, dn = F.two_scores(s, score, h)
            for both in (True, False):
                d = B.run(B.replace(M, score=wide(up), down=None if dn is None else wide(dn)), B.Version(score, parts=h, both=both, names=50, least=1, distinct=True, limits=B.Limits()))
                e = d["equity"]
                out[f"{score}|{h}|{'both' if both else 'buys'}"] = {"equity": round(float(e.iloc[-1])), "fall": round(float((e / e.cummax() - 1).min()), 5), "traded": round(float((d["traded"] / e).sum()), 3),
                                                                    "gross": round(float(((d["long"] - d["short"] + d["hedge"].abs()) / e).iloc[-1]), 3), "fees": round(float(d["fees"].sum() + d["borrowed"].sum())), "waiting": int(d["waiting"].sum()), "largest": round(float(d["largest"].max()), 4), "sector": round(float(d["sector"].max()), 4), "days": e,
                                                                    "curve": [[a, round(float(x))] for a, x in e.iloc[:: max(1, len(e) // 250)].items()]}
    spy = M.close[:, -1]
    f, curves = home / "accounts.parquet", {k: v.pop("days") for k, v in out.items()}
    log, moved = F.first_written(pd.read_parquet(f) if f.exists() else None, curves, stamp, J.sha((ROOT / "src/barstore/book/account.py").read_bytes()))
    save(log, f)
    first = log.sort_values("day").groupby("account")["equity"].last()
    for k, v in out.items():
        v["first_written"] = round(float(first[k]))
    return {"changed": moved, "start": str(M.days[0]), "as_of": str(M.days[-1]), "begin": 200_000, "spy": round(float(200_000 * spy[-1] / spy[0])), "rows": out}


def run(data_dir: str, now: dt.datetime | None = None) -> dict | None:
    warnings.filterwarnings("ignore")
    from precompute_plan import in_time
    t0, now, root = time.time(), now or dt.datetime.now(dt.timezone.utc), Path(data_dir, "opportunity")
    book = F.shipped()
    if not book:
        print("no models shipped yet")
        return None
    home = root / "quant"
    (home / "scores").mkdir(parents=True, exist_ok=True)
    as_of = json.loads(Path(data_dir, "strategy_signals.json").read_text())["as_of"]
    day, D = evening(data_dir, str(root), as_of)
    day = day[day.index.isin(D.pos)]
    stamp, late = now.isoformat(timespec="seconds"), not in_time(as_of, now, P.sessions_after(as_of, 1))
    f, paths = home / f"scores/{as_of}.parquet", {k: home / f"{k}.parquet" for k in ("picks", "results", "bench")}
    had = {k: pd.read_parquet(p) if p.exists() else None for k, p in paths.items()}
    lines = home / "evenings.jsonl"
    if f.exists():
        x = kept(home, as_of)                                           # written once: a second run shows what was written
        if not late and not {F.column(s, h, 1)[0] for s, h, _ in F.cohorts(book)} <= set(x):      # a model that joined after the evening was written and before its open: its own file, the first one stays
            new = tonight(D, day, as_of, book)
            new = new[[c for c in new if c not in x]]
            (home / "scores_add").mkdir(exist_ok=True)
            if not (home / f"scores_add/{as_of}.parquet").exists():
                save(new.rename_axis("ticker").reset_index(), home / f"scores_add/{as_of}.parquet")
                x = kept(home, as_of)
    else:
        x = tonight(D, day, as_of, book)
        if not late:
            save(x.rename_axis("ticker").reset_index(), f)
    mine = F.picks(x, as_of, book, have_only=True)
    picked = had["picks"]
    if not late:
        picked = F.add(had["picks"], mine, stamp)
        save(picked, paths["picks"])
        J.note(lines, {"as_of": as_of, "stocks": len(x), "picks": len(mine), "cohorts": len(F.cohorts(book)), "leads": sum(any(v.values()) for v in book["supported"].values()),
                       "code": {k: J.sha((ROOT / "src/barstore" / k).read_bytes()) for k in F.CODE}, "models": J.sha((ROOT / "src/barstore/quant/models.json").read_bytes()), "scores": J.sha(f.read_bytes()), "prices": J.versions(D, None)["prices"],
                       "execution": X.describe()}, stamp)
    z = doubts.find(D, data_dir)
    ends = Path(data_dir, "testset/endings.parquet")
    J.trust(D, z, pd.read_parquet(ends) if ends.exists() else None)
    res, sessions = had["results"], list(D.I)
    everybody = pd.concat([pd.read_parquet(g, columns=["ticker"]).assign(as_of=g.stem) for g in sorted((home / "scores").glob("*.parquet")) if g.stem in D.I] or [pd.DataFrame(columns=["ticker", "as_of"])], ignore_index=True)
    open_ = F.unsettled(everybody, res)                                 # by stock and holding time: one that settled does not close the evening for the others
    if open_:
        res = F.results(D, everybody[everybody["as_of"].isin(open_)], res, as_of)
        if len(res):
            save(res, paths["results"])
    bench = F.benchmark(everybody, res, had["bench"], sessions, as_of)
    if len(bench):
        save(bench, paths["bench"])
    record = F.judge(picked, res if res is not None else pd.DataFrame(), sessions, bench) if picked is not None and len(picked) else []
    acc = accounts(data_dir, home, book, stamp) if len(list((home / "scores").glob("*.parquet"))) > 1 else {}
    sec = pd.read_parquet(Path(data_dir, "securities.parquet"), columns=["ticker", "name", "industry"]).drop_duplicates("ticker").set_index("ticker")
    price = dict(zip(D.cols, D.raw.iloc[-1]))
    lists = []
    for h in F.HOLDS:
        for score in ("ridge", "logit", "momentum", "drift", "equal", *(("wave",) if str(h) in book["waves"] else ())):
            for side in ("buy", "short"):
                q = mine[(mine["score"] == score) & (mine["h"] == h) & (mine["side"] == side)]
                rows = []
                for r in q.to_dict("records"):
                    a = x.loc[r["ticker"]]
                    parts = sorted(((k, float(a[k])) for k in Q.FAMILIES), key=lambda p: -p[1] if side == "buy" else p[1])
                    rows.append({"ticker": r["ticker"], "name": sec["name"].get(r["ticker"]), "industry": sec["industry"].get(r["ticker"]), "close": price.get(r["ticker"]), "dollars": a["dollars"], "families": dict(parts), "rose": a[f"rose_{h}"], "move": a[f"move_{h}"], "worst": a[f"worst_{h}"], "ahead": a[f"ridge_{h}"],
                                 "cost": r["cost"], "cost_hard": r["cost_hard"], "available": r["available"] or None, **({"up": a[f"up_{h}"], "dn": a[f"dn_{h}"], "ready": bool(a[f"ready_{h}_{side}"])} if score == "wave" else {})})
                lists.append({"h": h, "score": score, "side": side, "supported": bool(book["supported"].get(f"{score} {h}", {}).get(side)), "rows": rows})
    found = {s: {"found": int(x[f"found_{s}"].sum()), **{str(h): {"fit": int(x[f"wave_{h}_{s}"].notna().sum()), "ready": int(x[f"ready_{h}_{s}"].sum())} for h in F.HOLDS if str(h) in book["waves"]}} for s in ("buy", "short")}
    out = clean({"as_of": as_of, "trade_date": P.sessions_after(as_of, 1), "updated": stamp, "stocks": len(x), "lists": lists, "steps": found, "abstains": not any(l["supported"] for l in lists), "words": F.WORDS, "personas": {str(k): v for k, v in F.PERSONA.items()},
                 "record": record, "needed": F.ENOUGH, "evenings": 0 if picked is None else int(picked["as_of"].nunique()), "since": None if picked is None or picked.empty else str(picked["as_of"].min()), "whole": J.whole(lines), "accounts": acc})
    (root / "quant.json.tmp").write_text(json.dumps(out, allow_nan=False, separators=(",", ":")))
    os.replace(root / "quant.json.tmp", root / "quant.json")
    print(f"predictions {as_of}: {len(x)} stocks, {len(mine)} picks in {len(F.cohorts(book))} cohorts, {out['evenings']} evenings kept, {'nothing supported: under observation only' if out['abstains'] else 'supported lists'}; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", str(ROOT / "data")))
