"""The opportunity board, every evening after the predictions. No API calls. Rules: src/barstore/alpha/, docs/research/2027-01-01-phase-5-1-and-6-rules.md.
  data/opportunity/board/engines/DAY.parquet    what the four engines and their combinations said about every stock, written once, before the next open
  data/opportunity/board/{leads,picks,ends,moves}.parquet, evenings.jsonl    the leads with their plans; the lists followed in the forward test; how leads ended; large moves and whether the board had them
  data/opportunity/board.json                   the page

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_board.py"""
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
from barstore import news_store, plan as PL  # noqa: E402
from barstore.alpha import board as B, engines as E, fusion as U, lessons as LS, plans as P, study as SD  # noqa: E402
from barstore.intel import answers as A, forward as J, lifecycle as W  # noqa: E402
from barstore.lab import doubts, execution as X  # noqa: E402
from barstore.quant import factors as Q, forward as F, model as L, study as Y, waves as V  # noqa: E402
from precompute_intel import NEWS_DAYS, catalysts, named, sessions_between  # noqa: E402
from precompute_journal import RECENT, clean, evening  # noqa: E402
from precompute_quant import kept, save  # noqa: E402

SHOWN, LEAST = 6, 50                                    # opportunities shown for each category and side; cases before a past average is shown
CATS = ("micro", "short", "medium")
CODE = ("alpha/engines.py", "alpha/fusion.py", "alpha/board.py", "alpha/plans.py", "opportunity/outcomes.py", "intel/lifecycle.py", "lab/execution.py")
ORDER = {B.VALID: 0, B.PAPER: 1, B.RESEARCH: 2, B.OBSERVE: 3}


def look(D, day: pd.DataFrame, quant: pd.DataFrame, study: dict) -> tuple[pd.DataFrame, dict, pd.Series]:
    """(one row a stock: facts, factors, engines and their combinations, wave stages and states, chance of a large move; the places of the engines' facts; the usual daily swing)."""
    b = W.base(D.c, D.spy)
    got, seen, _ = E.run(D, b)
    waves = {c: W.category(c, D.c, D.v, b) for c in W.CATEGORIES}
    states = B.wave_states(D, b, {c: waves[c] for c in CATS})
    j = np.array([D.pos[t] for t in day.index])
    last = np.full(len(j), D.T - 1)
    z = day.join(quant[["momentum", "residual", "drift", "equal"]])
    z = pd.concat([z, E.table(got, last, j).set_index(day.index)], axis=1)
    for c in CATS:
        for s, u in ((1, "up"), (-1, "dn")):
            z[f"{c}_{u}_stage"], z[f"{c}_{u}_state"] = waves[c][s]["stage"][-1, j], states[c][s][-1, j]
            same = states[c][s][:, j] == states[c][s][-1, j]
            z[f"{c}_{u}_days"] = np.where(same.all(0), len(same), same[::-1].argmin(0))
            z[f"{c}_{u}_size"] = waves[c][s]["size"][-1, j]
    z["long_up_size"] = waves["long"][1]["size"][-1, j]
    z["average"], z["count"] = U.average(z), np.subtract(*U.sides(z)).astype(float)
    tide = pd.DataFrame(Q.tide(z.assign(date="x")), z.index, [f"t_{k}" for k in Q.TIDE])
    z["t_m_spy_200"] = tide["t_m_spy_200"]
    for h, w in study["weights"].items():
        z[f"learned_{h}"] = L.say(U.inputs(z, "learned"), np.array(w))
    x, book = A.design(z.assign(date="x")), F.shipped()
    for h in F.HOLDS:
        z[f"large_{h}"] = V.place(L.say(x, np.array(book["waves"][str(h)]["move"]), True))
    return z, {k: v[-1, j] for k, v in seen.items()}, pd.Series(b["sd"].to_numpy(float)[-1, j], day.index)


def leads(z: pd.DataFrame, swing: pd.Series, study: dict, report: np.ndarray, doubt: set, forward: dict) -> pd.DataFrame:
    """Every opportunity of tonight: one row for each stock, side, category and holding time. A stock that fits on both sides is taken on the side with more engines for it, and on neither when they are equal."""
    out, e = [], study["evidence"]
    hard = X.availability(z["si"], z["dollars"]) == X.HARD
    for s, w in ((1, "buy"), (-1, "short")):
        fits, (yes, no) = B.candidate(z, s, report), B.support(z, s)
        for h in F.HOLDS:
            order = B.place(z[f"learned_{h}"] if study["way"] == "learned" else z["average"])
            for k, v in B.kinds(z.assign(large=z[f"large_{h}"]), s).items():
                if h not in v or not v[h].any():
                    continue
                i = np.flatnonzero(v[h])
                st = z[f"{B.WAVE[h]}_{'up' if s > 0 else 'dn'}_state"].to_numpy()
                near, key = B.near(z, s, st, swing), f"{k}|{w}|{h}"
                out.append(pd.DataFrame({"ticker": z.index[i], "side": w, "kind": k, "h": h, "yes": yes[i], "no": no[i], "state": st[i], "near": near[i], "order": s * order[i], "report_in": report[i],
                                         "class": [B.OBSERVE if t in doubt else B.classify(bool(fits[a]), e.get(key), bool(near[a]), bool(s < 0 and hard[a]), forward.get(key)) for a, t in zip(i, z.index[i])]}))
    q = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["ticker", "side", "kind", "h", "yes", "no", "state", "near", "order", "report_in", "class"])
    lead = q.groupby(["ticker", "side"])[["yes", "no"]].first()
    lead = (lead["yes"] - lead["no"]).unstack().reindex(columns=["buy", "short"])
    clash = lead.dropna()
    keep = pd.Series(np.select([clash["buy"] > clash["short"], clash["short"] > clash["buy"]], ["buy", "short"], ""), clash.index)
    other = q["ticker"].map(keep)
    q = q[other.isna() | other.eq(q["side"])].copy()
    q["place"] = 50 + 100 * q["order"].astype(float)                          # of 100: where it stands among tonight's stocks, for its side
    return q.sort_values(["order", "ticker", "h"], ascending=[False, True, True]).reset_index(drop=True)


def lists(z: pd.DataFrame, q: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """What the forward test follows from this evening: the 20 best of every engine and combination on both sides at every holding time, and every lead by its class and by its category."""
    one, rate, hard = X.one_way(z["dollars"], z["vol_21"]), X.borrow_rate(z["si"], z["dollars"]), X.borrow_hard(z["si"], z["dollars"])
    there, at, out = np.array(X.WORDS)[X.availability(z["si"], z["dollars"])], {t: i for i, t in enumerate(z.index)}, []

    def put(name, h, side, i):
        i = np.asarray(i, int)
        out.append(pd.DataFrame({"as_of": as_of, "score": name, "h": h, "side": "buy" if side > 0 else "short", "place": np.arange(1, len(i) + 1), "ticker": z.index[i], "persona": Y.PERSONA[h], "cost": 2 * one[i] + (rate[i] * h / X.YEAR if side < 0 else 0.0),
                                 "cost_hard": 2 * one[i] + (hard[i] * h / X.YEAR if side < 0 else 0.0), "available": there[i] if side < 0 else ""}))
    for h in F.HOLDS:
        for name, v in {**{k: z[f"{k}_dir"] for k in E.NAMES}, "average": z["average"], "count": z["count"] + z["average"], "learned": z[f"learned_{h}"]}.items():
            for s in (1, -1):
                put(name, h, s, (s * v.astype(float)).reset_index(drop=True).dropna().sort_values(ascending=False, kind="stable").index[:F.TOP])
    for (h, w, c), g in q.groupby(["h", "side", "class"]):
        put(f"class {c}", h, 1 if w == "buy" else -1, [at[t] for t in dict.fromkeys(g["ticker"])])
    for (h, w, k), g in q[q["class"].ne(B.OBSERVE)].groupby(["h", "side", "kind"]):
        put(f"kind {k}", h, 1 if w == "buy" else -1, [at[t] for t in g["ticker"]])
    return pd.concat(out, ignore_index=True)


def follow(D, book: pd.DataFrame, had: pd.DataFrame | None, results: pd.DataFrame, today: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(where every lead stands today, the endings written so far: each once, on the day it is known). A lead with a doubtful price in between has no result."""
    w = {"open": D.o.to_numpy(float), "high": D.h.to_numpy(float), "low": D.l.to_numpy(float), "close": D.c.to_numpy(float)}
    day, sd, key = {d: i for i, d in enumerate(D.I)}, W.base(D.c, D.spy)["sd"].to_numpy(float), ["as_of", "ticker", "side", "kind", "h"]
    rows = []
    for r in book[key + ["swing", "class", "stop", "target", "close"]].to_dict("records"):
        j = D.pos.get(r["ticker"])
        t = day.get(r["as_of"])
        if j is None or t is None:
            rows.append({**r, "status": P.LOST, "ret": None, "days": 0, "left": None})
            continue
        x = P.progress(w, r["swing"], t, j, 1 if r["side"] == "buy" else -1, r["h"])
        end = x["left"] if x["left"] is not None else D.T - 1
        if x["status"] not in (P.WAITING, P.NO_FILL) and D.doubted[min(end + 1, D.T), j] != D.doubted[min(t + 2, D.T), j]:
            x |= {"status": "no result: a doubtful price", "ret": None}
        rows.append({**r, **x, "left": None if x["left"] is None else str(D.I[x["left"]])})
    now = pd.DataFrame(rows)
    if now.empty:
        return now, had if had is not None else pd.DataFrame()
    over = now[now["as_of"].map(day).fillna(D.T).to_numpy(int) + now["h"].to_numpy(int) < D.T]                       # the reason needs the whole time: what came after a stop counts
    if had is not None and len(had):
        over = over[~pd.MultiIndex.from_frame(over[key]).isin(pd.MultiIndex.from_frame(had[key]))]
    new = []
    res = F.latest(results).set_index(["as_of", "ticker", "h"])["avg"] if len(results) else pd.Series(dtype=float)
    for r in over[over["ret"].notna() & (over["status"] != P.RUNNING)].to_dict("records"):
        s, t, j = 1 if r["side"] == "buy" else -1, day[r["as_of"]], D.pos[r["ticker"]]
        hi, lo, e = w["high"][t + 1: t + 1 + r["h"], j], w["low"][t + 1: t + 1 + r["h"], j], w["open"][t + 1, j]
        best, worst = (np.nanmax(hi) / e - 1, np.nanmin(lo) / e - 1) if s > 0 else (1 - np.nanmin(lo) / e, 1 - np.nanmax(hi) / e)
        a, b = (float(v) for v in P.distances(r["swing"], r["h"]))
        ahead = float(s * res.get((r["as_of"], r["ticker"], r["h"]), np.nan))
        new.append({**{k: r[k] for k in [*key, "class", "status", "ret", "days", "left"]}, "best": float(best), "worst": float(worst), "ahead": ahead, "reason": LS.reason(r["status"], r["ret"], ahead, best, worst, a, b), "known_on": today})
    ends = pd.DataFrame(new)
    return now, pd.concat([x for x in (had, ends) if x is not None and len(x)], ignore_index=True) if len(ends) or had is not None else ends


def misses(D, book: pd.DataFrame, home: Path, had: pd.DataFrame | None, today: str) -> pd.DataFrame:
    """Large moves of the last 10 and 21 sessions, and whether the board had named the stock when they began. Each evening once."""
    out = [] if had is None else [had]
    for h in (10, 21):
        if D.T <= h + 1 or (had is not None and len(had) and ((had["today"] == today) & (had["h"] == h)).any()):
            continue
        began = str(D.I[-1 - h])
        f = home / f"engines/{began}.parquet"
        if not f.exists():
            continue
        known = set(pd.read_parquet(f, columns=["ticker"])["ticker"])
        sound = D.doubted[D.T] == D.doubted[D.T - h]
        move = pd.Series((D.c.iloc[-1] / D.o.iloc[-h] - 1).where(sound), D.cols)
        q = book[book["as_of"] == began]
        rows = LS.missed(move[move.index.isin(known)], h, {s: set(q.loc[q["side"] == s, "ticker"]) for s in ("buy", "short")}, known)
        if rows:
            out.append(pd.DataFrame(rows).assign(began=began, today=today))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["ticker", "h", "side", "move", "was", "began", "today"])


def words(r: dict, z: pd.Series, seen: dict, i: int, group: dict, agree: list, differ: list, mk: str) -> tuple[list[str], list[str]]:
    """What speaks for a lead and what against it, each from a number that is on the board."""
    s, yes, no = 1 if r["side"] == "buy" else -1, [], []
    for k, e in E.ENGINES.items():
        d = s * (z[f"{k}_dir"] if np.isfinite(z[f"{k}_dir"]) else 0.0)
        facts = sorted(((s * float(seen[f][i]), w) for f, w in e.inputs.items() if np.isfinite(seen[f][i])), reverse=True)
        run = int(abs(z[f"{k}_run"]))
        if d >= E.STRONG and facts:
            yes.append(f"{e.name}: " + "; ".join(f"{w[0].lower() + w[1:]} ({50 + 100 * p:.0f} of 100)" for p, w in facts[:2]) + (f". Strong for {run} {'session' if run == 1 else 'sessions'}" if run else ""))
        elif d <= -E.STRONG and facts:
            no.append(f"{e.name} points the other way: {facts[-1][1][0].lower() + facts[-1][1][1:]} ({50 + 100 * facts[-1][0]:.0f} of 100)")
        if z[f"{k}_cover"] < B.COVER:
            no.append(f"{e.name}: only {z[f'{k}_cover']:.0%} of its facts are known")
    g = group.get(r["industry"])
    if g and g != "steady":
        (yes if g in (("strengthening", "emerging") if s > 0 else ("weakening", "fading")) else no).append(f"Its industry is {g}")
    if mk in ("bullish", "bearish"):
        (yes if (mk == "bullish") == (s > 0) else no).append(f"The market is {mk}")
    if agree:
        yes.append("Named on the same side by " + ", ".join(x["name"] for x in agree[:3]))
    if differ:
        no.append("Named on the other side by " + ", ".join(x["name"] for x in differ[:3]))
    if np.isfinite(r["report_in"]) and r["report_in"] <= r["h"]:
        no.append(f"Reports earnings in {int(r['report_in'])} sessions, within the holding time")
    if not r["near"]:
        no.append("It has already run: wait for a better price")
    if s < 0 and z["si"] >= .15:
        no.append(f"{z['si']:.0%} of its shares are already sold short: a rise can turn violent")
    return yes, no


def why_not(r: dict, e: dict | None, cover: float, hard: bool, doubt: bool) -> list[str]:
    """What keeps a lead from the next class."""
    c = r["class"]
    if c == B.OBSERVE:
        return [x for x, m in (("A price day of the last three months is doubtful", doubt), ("fewer than two engines are strong for it", r["yes"] < 2), ("an engine is strong against it", r["no"] > 0), ("too few facts are known", cover < B.COVER), ("it reports within two sessions", np.isfinite(r["report_in"]) and r["report_in"] <= B.SOON)) if m]
    if c == B.RESEARCH:
        return [x for x, m in (("past cases like it did not make money after costs in both periods", not B.paid(e)), ("it has already run", not r["near"]), ("its shares are probably hard to borrow", hard)) if m]
    return ["its past gains could be luck" if not (e or {}).get("proven") else "", "its forward test has no 20 finished evenings yet"] if c == B.PAPER else []


def run(data_dir: str, now: dt.datetime | None = None) -> dict | None:
    warnings.filterwarnings("ignore")
    from precompute_plan import in_time
    t0, now, root, study = time.time(), now or dt.datetime.now(dt.timezone.utc), Path(data_dir, "opportunity"), SD.shipped()
    if not study:
        print("no study shipped yet")
        return None
    home = root / "board"
    (home / "engines").mkdir(parents=True, exist_ok=True)
    js = lambda p: json.loads(Path(p).read_text())
    signals = js(Path(data_dir, "strategy_signals.json"))
    as_of, intel = signals["as_of"], js(root / "intel.json")
    day, D = evening(data_dir, str(root), as_of)
    day = day[day.index.isin(D.pos)]
    quant = kept(root / "quant", as_of).reindex(day.index)
    stamp, late = now.isoformat(timespec="seconds"), not in_time(as_of, now, PL.sessions_after(as_of, 1))
    paths = {k: home / f"{k}.parquet" for k in ("leads", "picks", "ends", "moves")}
    had = {k: pd.read_parquet(p) if p.exists() else None for k, p in paths.items()}
    z, seen, swing = look(D, day, quant, study)
    up = pd.read_parquet(Path(data_dir, "earnings_upcoming.parquet"), columns=["ticker", "report_date", "timing"])
    up = up[up["report_date"].astype(str).str[:10] > as_of].sort_values("report_date").drop_duplicates("ticker")
    upcoming = {r["ticker"]: {"date": str(r["report_date"])[:10], "timing": r["timing"]} for r in up.to_dict("records")}
    end = (pd.Timestamp(as_of) + pd.Timedelta(days=100)).strftime("%Y-%m-%d")
    far = {d: sessions_between(as_of, d) for d in {x["date"] for x in upcoming.values()} if d <= end}
    report = np.array([far.get(upcoming[t]["date"], np.nan) if t in upcoming else np.nan for t in day.index], float)
    bad = doubts.find(D, data_dir)
    doubt = set(bad.loc[bad["doubt"] & (bad["date"] >= D.I[-RECENT]), "ticker"])
    ends_ = Path(data_dir, "testset/endings.parquet")
    J.trust(D, bad, pd.read_parquet(ends_) if ends_.exists() else None)
    sessions, res = list(D.I), pd.read_parquet(root / "quant/results.parquet") if (root / "quant/results.parquet").exists() else pd.DataFrame()
    judged = F.judge(had["picks"], res, sessions) if had["picks"] is not None and len(had["picks"]) else []
    by = {f"{r['score'][5:]}|{r['side']}|{r['h']}": r for r in judged if r["score"].startswith("kind ")}
    q = leads(z, swing, study, report, doubt, by)
    price = dict(zip(D.cols, D.raw.iloc[-1].astype(float)))
    one, rate, rate_hard = (pd.Series(f, z.index) for f in (X.one_way(z["dollars"], z["vol_21"]), X.borrow_rate(z["si"], z["dollars"]), X.borrow_hard(z["si"], z["dollars"])))
    there = pd.Series(np.array(X.WORDS)[X.availability(z["si"], z["dollars"])], z.index)
    fee = lambda t, side, h, r=rate: float(2 * one[t] + (r[t] * h / X.YEAR if side == "short" else 0.0))
    plan = [P.tonight(price[r.ticker], float(swing[r.ticker]), 1 if r.side == "buy" else -1, int(r.h), fee(r.ticker, r.side, r.h)) for r in q.itertuples()]
    for k in ("entry", "stop", "target", "risk", "gain", "cost", "ratio"):
        q[k] = [p[k] for p in plan]
    q["swing"], q["close"] = q["ticker"].map(swing).astype(float), q["ticker"].map(price).astype(float)
    sec = pd.read_parquet(Path(data_dir, "securities.parquet"), columns=["ticker", "name", "industry", "sector"]).drop_duplicates("ticker").set_index("ticker")
    q["industry"] = q["ticker"].map(sec["industry"])
    # written once, before the next open; a second run shows the same evening
    lines, f = home / "evenings.jsonl", home / f"engines/{as_of}.parquet"
    book, picked = had["leads"], had["picks"]
    if not late:
        if not f.exists():
            save(z[[*[f"{k}_{a}" for k in E.NAMES for a in E.OUT], "average", "count", *[f"learned_{h}" for h in F.HOLDS], *[f"large_{h}" for h in F.HOLDS], *[f"{c}_{u}_state" for c in CATS for u in ("up", "dn")]]].rename_axis("ticker").reset_index(), f)
        if book is None or as_of not in set(book["as_of"]):
            new = q.assign(as_of=as_of, recorded_at=stamp, market=intel["market"]["state"], way=study["way"])
            book = new if book is None else pd.concat([book, new], ignore_index=True)
            save(book, paths["leads"])
            picked = F.add(had["picks"], lists(z, q, as_of), stamp)
            save(picked, paths["picks"])
            J.note(lines, {"as_of": as_of, "stocks": len(z), "leads": len(q), **{c: int(q["class"].eq(c).sum()) for c in ORDER}, "code": {k: J.sha((ROOT / "src/barstore" / k).read_bytes()) for k in CODE}, "study": J.sha((ROOT / "src/barstore/alpha/study.json").read_bytes()),
                           "engines": J.sha(f.read_bytes()), "list": J.sha(new.drop(columns=["recorded_at"]).to_json().encode()), "prices": J.versions(D, None)["prices"]}, stamp)
    judged = F.judge(picked, res, sessions) if picked is not None and len(picked) else []
    stand, ends = follow(D, book, had["ends"], res, as_of) if book is not None and len(book) else (pd.DataFrame(), pd.DataFrame())
    moves = misses(D, book if book is not None else pd.DataFrame(columns=["as_of", "side", "ticker"]), home, had["moves"], as_of)
    for k, x in (("ends", ends), ("moves", moves)):
        if len(x):
            save(x, paths[k])
    # the page
    from barstore.system import rulebook
    who = named(signals, {(r["n"], r["side"]): r["grade"] for r in rulebook.RESULTS["rows"]})
    group = {g["name"]: g["state"] for g in [*intel["industries"], *intel["sectors"]]}
    show = []
    for (k, w), g in q.assign(rank_=q["class"].map(ORDER)).sort_values(["rank_", "order"], ascending=[True, False]).groupby(["kind", "side"], sort=False):
        if k != "watch":
            g = g[g["class"].ne(B.OBSERVE)]
        show.append(g.drop_duplicates("ticker").head(SHOWN))
    show = pd.concat(show) if show else q.iloc[:0]
    cases = root / "alike.parquet"
    now_ = z.assign(**{f"{c}_up_size": z[f"{c}_up_size"] for c in W.CATEGORIES})
    like = A.similar(now_, sorted(set(show["ticker"])), pd.read_parquet(cases)) if cases.exists() and len(show) else {}
    news = news_store.load(data_dir, since=(pd.Timestamp(as_of) - pd.Timedelta(days=NEWS_DAYS)).strftime("%Y-%m-%d"))
    tags: dict[str, list[int]] = {}
    for i, x in enumerate(news["tags"]):
        for t in x:
            if t.startswith("stock:"):
                tags.setdefault(t[6:], []).append(i)
    at, rows = {t: i for i, t in enumerate(z.index)}, []
    also = q.groupby(["ticker", "side"])["kind"].agg(lambda x: list(dict.fromkeys(x))).to_dict()
    for r in show.to_dict("records"):
        t, h, s = r["ticker"], int(r["h"]), 1 if r["side"] == "buy" else -1
        a, key, mine = z.loc[t], f"{r['kind']}|{r['side']}|{h}", who.get(t, [])
        e = study["evidence"].get(key)
        agree, differ = [x for x in mine if x["side"] == r["side"]], [x for x in mine if x["side"] != r["side"]]
        yes, no = words(r, a, seen, at[t], group, agree, differ, intel["market"]["state"])
        u, cat = "up" if s > 0 else "dn", B.WAVE[h]
        like_, fr = like.get(t), by.get(key)
        story = catalysts(t, sec["name"].get(t), day.loc[t].to_dict(), sessions, upcoming, news.iloc[tags.get(t, [])].sort_values("at", ascending=False))
        rows.append({k: r[k] for k in ("ticker", "side", "kind", "h", "class", "place", "close", "industry", "near")} | {
            "name": sec["name"].get(t), "sector": sec["sector"].get(t), "group": group.get(r["industry"]), "persona": Y.PERSONA[h], "also": [k for k in also[(t, r["side"])] if k != r["kind"]],
            "wave": {"type": B.TYPES[h], "state": B.STATES[int(r["state"])], "sessions": int(a[f"{cat}_{u}_days"]), "travelled": float(a[f"{cat}_{u}_size"])},
            "engines": {k: {"place": 50 + 100 * s * float(np.nan_to_num(a[f"{k}_dir"])), "cover": float(a[f"{k}_cover"]), "run": int(s * a[f"{k}_run"]), "gain": 100 * s * float(np.nan_to_num(a[f"{k}_gain"]))} for k in E.NAMES},
            "large": 100 * float(a[f"large_{h}"]), "cover": float(U.coverage(z.loc[[t]])[0]), "for": yes, "against": no, "why_not": [x for x in why_not(r, e, float(U.coverage(z.loc[[t]])[0]), there[t] == X.WORDS[X.HARD], t in doubt) if x],
            "plan": P.tonight(price[t], float(swing[t]), s, h, fee(t, r["side"], h)) | ({"borrow": float(rate[t]), "borrow_hard": float(rate_hard[t]), "available": there[t]} if s < 0 else {}), "dollars": float(a["dollars"]), "swing": float(swing[t]),
            "catalysts": story, "report": upcoming.get(t, {}).get("date"), "strategies": [x["name"] for x in agree[:4]], "alike": like_ and {"cases": like_["cases"], "h": (k_ := "21" if h <= 21 else "63"), **like_["holds"][k_], "closest": like_["closest"][:3]},
            "forward": fr and {k: fr.get(k) for k in ("evenings", "over", "done", "net")}})
    live = stand[stand["status"].isin([P.RUNNING, P.WAITING]) | stand["left"].ge(sessions[-10])] if len(stand) else stand
    broke = live[live["status"].eq(P.WORDS[P.STOPPED]) & live["class"].ne(B.OBSERVE)] if len(live) else live
    failed = []
    for r in live[live["status"].isin([P.RUNNING]) & live["class"].ne(B.OBSERVE)].to_dict("records") if len(live) else []:
        if r["ticker"] in z.index and z.at[r["ticker"], f"{B.WAVE[r['h']]}_{'up' if r['side'] == 'buy' else 'dn'}_state"] == 7:
            failed.append({**r, "status": "its wave failed"})
    gone = [{k: r[k] for k in ("as_of", "ticker", "side", "kind", "h", "status", "ret", "days")} | {"name": sec["name"].get(r["ticker"])} for r in [*broke.to_dict("records"), *failed]]
    fine = stand[stand["class"].ne(B.OBSERVE)] if len(stand) else stand
    track = [{"class": c, "side": w, "leads": len(g), **{k: int(g["status"].eq(v).sum()) for k, v in (("waiting", P.WAITING), ("running", P.RUNNING), ("target", "target"), ("stop", "stop"), ("time", "time"), ("no_fill", P.NO_FILL))}} for (c, w), g in fine.groupby(["class", "side"])] if len(fine) else []
    m = moves[moves["today"] == as_of] if len(moves) else moves
    caught = [{"h": int(h), "side": w, "moves": len(g), **{k: int(g["was"].eq(v).sum()) for k, v in (("named", "named"), ("wrong", "named the other way"), ("seen", "seen, not named"))}} for (h, w), g in m.groupby(["h", "side"])] if len(m) else []
    counts = {k: {w: {c: int(((q["kind"] == k) & (q["side"] == w) & (q["class"] == c)).sum()) for c in ORDER} for w in ("buy", "short")} for k in B.KINDS}
    out = clean({"as_of": as_of, "trade_date": PL.sessions_after(as_of, 1), "updated": stamp, "stocks": len(z), "market": {k: intel["market"][k] for k in ("state", "since", "sessions")}, "rows": rows, "counts": counts, "kinds": {k: {"name": v[0], "why": v[2]} for k, v in B.KINDS.items()},
                 "classes": B.CLASSES, "engines": {k: {"name": e.name, "idea": e.idea, "h": e.horizon, "fails": e.fails} for k, e in E.ENGINES.items()}, "way": study["way"], "gone": gone, "track": track, "caught": caught, "reasons": LS.tally(ends) if len(ends) else [], "reason_words": LS.REASONS, "promote": LS.PROMOTE,
                 "record": [r for r in judged if not r["score"].startswith("class observation")], "needed": F.ENOUGH, "evenings": 0 if picked is None else int(picked["as_of"].nunique()), "since": None if picked is None else str(picked["as_of"].min()), "whole": J.whole(lines)})
    (root / "board.json.tmp").write_text(json.dumps(out, allow_nan=False, separators=(",", ":")))
    os.replace(root / "board.json.tmp", root / "board.json")
    print(f"board {as_of}: {len(z)} stocks, {len(q)} leads ({', '.join(f'{int(q['class'].eq(c).sum())} {c}' for c in ORDER)}), {len(rows)} shown; {out['evenings']} evenings kept; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", str(ROOT / "data")))
