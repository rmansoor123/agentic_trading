"""The opportunity board, every evening after the predictions. No API calls. Rules: src/barstore/alpha/, docs/research/2027-01-01-phase-5-1-and-6-rules.md, 2027-01-01-phase-6-1-and-7-rules.md.
  data/opportunity/board/engines/DAY.parquet    what the four engines and their combinations said about every stock, written once, before the next open
  data/opportunity/board/{leads,picks,ends,moves}.parquet, evenings.jsonl    the leads with their plans; the lists followed in the forward test; how leads ended; large moves and whether the board had them
  data/opportunity/board/paper/{seen,evenings,events}/DAY.parquet, evenings.jsonl    the paper trades (trade/paper.py): new opportunities, how each one alive stands, what became of the orders. Each written once
  data/opportunity/board/reports/DAY.parquet    the dates on which companies were expected to report, as known that evening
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
from barstore.trade import follow as TF, paper as PT, portfolio as PF, qualify as QF, ranges as RG, readiness as RD, rules as R, study as TS  # noqa: E402
from barstore.trade.world import World  # noqa: E402
from precompute_intel import NEWS_DAYS, catalysts, named, sessions_between  # noqa: E402
from precompute_journal import RECENT, clean, evening  # noqa: E402
from precompute_quant import kept, save  # noqa: E402

SHOWN, LEAST = 6, 50                                    # opportunities shown for each category and side; cases before a past average is shown
CATS = ("micro", "short", "medium")
CODE = ("alpha/engines.py", "alpha/fusion.py", "alpha/board.py", "alpha/plans.py", "opportunity/outcomes.py", "intel/lifecycle.py", "lab/execution.py", "trade/rules.py", "trade/follow.py", "trade/qualify.py", "trade/readiness.py", "trade/paper.py", "trade/world.py")
ORDER = {B.VALID: 0, B.PAPER: 1, B.RESEARCH: 2, B.OBSERVE: 3}


def look(D, day: pd.DataFrame, quant: pd.DataFrame, study: dict) -> tuple[pd.DataFrame, dict, pd.Series, World]:
    """(one row a stock: facts, factors, engines and their combinations, wave stages and states, chance of a large move; the places of the engines' facts; the usual daily swing; the prices and daily facts a trade can meet)."""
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
    return z, {k: v[-1, j] for k, v in seen.items()}, pd.Series(b["sd"].to_numpy(float)[-1, j], day.index), World.build(D, b, got, states)


def leads(z: pd.DataFrame, swing: pd.Series, study: dict, trades: dict, report: np.ndarray, doubt: set, forward: dict) -> pd.DataFrame:
    """Every opportunity of tonight, found by the function that found the past ones (trade/qualify.py): one row for each stock, side, category and holding time, with the full name of the strategy that would trade it and the class of the evidence for
    exactly that strategy. forward: strategy -> its finished paper trades."""
    e = trades["evidence"]
    q = QF.rows(z, swing.to_numpy(float), None, np.array([t in doubt for t in z.index]))
    q["ticker"], q["side"], q["report_in"] = z.index[q["i"].to_numpy(int)], np.where(q["side"] > 0, "buy", "short"), report[q["i"].to_numpy(int)]
    place = {h: B.place(z[f"learned_{h}"] if study["way"] == "learned" else z["average"]) for h in F.HOLDS}
    q["order"] = np.array([place[h][i] for h, i in zip(q["h"], q["i"].astype(int))], float) * np.where(q["side"] == "buy", 1, -1)
    q["main"] = [main_plan(trades, w, h).id for w, h in zip(q["side"], q["h"])]
    q["strategy"] = [R.strategy(k, w, h, R.plan(m)) for k, w, h, m in zip(q["kind"], q["side"], q["h"], q["main"])]
    q["class"] = [B.classify(bool(a), bool(n), bool(x), y, e.get(f"{k}|{w}|{h}"), forward.get(y)) for a, n, x, y, k, w, h in zip(q["fits"], q["near"], q["hard"], q["strategy"], q["kind"], q["side"], q["h"])]
    q["open"] = q["open"].astype(bool) & q["kind"].ne("watch")
    q["place"] = 50 + 100 * q["order"]                                       # of 100: where it stands among tonight's stocks, for its side
    return q.drop(columns="i").sort_values(["order", "ticker", "h"], ascending=[False, True, True]).reset_index(drop=True)


def main_plan(trades: dict, side: str, h: int) -> R.Plan:
    """The one plan an opportunity is judged by: that of phase 6, unless another was better in both periods of the past."""
    n = trades["use"][f"{side}|{h}"]
    return R.USUAL if n == "usual plan" else R.plan(n)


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


def endings(W, seen: pd.DataFrame, stand: pd.DataFrame, had: pd.DataFrame | None, today: str) -> pd.DataFrame:
    """Why each opportunity whose time is over ended as it did, with its main plan. Once for each, on the evening it is known: what came after a stop counts, so the whole time must have passed."""
    if stand.empty:
        return had if had is not None else pd.DataFrame()
    x = stand[(stand["t"] + stand["h"] < W.T) & stand["how"].isin(TF.OVER)].merge(seen[["id", "kind", "class", "sd"]], on="id")
    if had is not None and len(had):
        x = x[~x["id"].isin(had["id"])]
    new, word_ = [], {TF.STOP: P.WORDS[P.STOPPED], TF.TARGET: P.WORDS[P.REACHED]}
    for r in x.to_dict("records"):
        s, a, b, j = r["side"], r["at"], r["t"] + r["h"], r["j"]
        hi, lo, e = W["high"][a: b + 1, j], W["low"][a: b + 1, j], r["px"]
        best, worst = (np.nanmax(hi) / e - 1, np.nanmin(lo) / e - 1) if s > 0 else (1 - np.nanmin(lo) / e, 1 - np.nanmax(hi) / e)
        risk, gain = (float(v) for v in P.distances(r["sd"], r["h"]))
        ahead = float(s * (W["last"][b, j] / e - W["avg_c"][b] / W["avg_o"][a]))
        status = word_.get(r["how"], P.WORDS[P.TIME])
        new.append({"id": r["id"], "ticker": r["ticker"], "side": "buy" if s > 0 else "short", "kind": r["kind"], "h": r["h"], "class": r["class"], "status": status, "ret": r["ret"], "net": r["ret"] - r["cost"], "days": r["days"], "best": float(best), "worst": float(worst), "ahead": ahead,
                    "reason": LS.reason(status, r["ret"], ahead, best, worst, risk, gain), "known_on": today})
    return pd.concat([v for v in (had, pd.DataFrame(new)) if v is not None and len(v)], ignore_index=True) if new or (had is not None and len(had)) else pd.DataFrame()


def misses(D, book: pd.DataFrame, home: Path, had: pd.DataFrame | None, today: str) -> pd.DataFrame:
    """Large moves that ended today, over each holding time, and what had been said when they began: among the opportunities (`was`), and on the page itself (`page`: yes, no, or nothing before that was kept). Each evening once.
    book: as_of, side, ticker, class."""
    out = [] if had is None else [had]
    for h in F.HOLDS:
        if D.T <= h + 1 or (had is not None and len(had) and ((had["today"] == today) & (had["h"] == h)).any()):
            continue
        began = str(D.I[-1 - h])
        f, g = home / f"engines/{began}.parquet", home / f"paper/evenings/{began}.parquet"
        if not f.exists():
            continue
        known = set(pd.read_parquet(f, columns=["ticker"])["ticker"])
        sound = D.doubted[D.T] == D.doubted[D.T - h]
        move = pd.Series((D.c.iloc[-1] / D.o.iloc[-h] - 1).where(sound), D.cols)
        q = book[(book["as_of"] == began) & book["class"].ne(B.OBSERVE)]                       # an observation was no candidate
        rows = pd.DataFrame(LS.missed(move[move.index.isin(known)], h, {s: set(q.loc[q["side"] == s, "ticker"]) for s in ("buy", "short")}, known))
        if len(rows):
            page = None
            if g.exists():
                x = pd.read_parquet(g, columns=["id", "shown"])
                page = {tuple(i.rsplit("-", 6)[:2]) for i in x.loc[x["shown"], "id"]}                 # TICKER-side-kind-h-YYYY-MM-DD
            rows["page"] = None if page is None else ["yes" if (t, s) in page else "no" for t, s in zip(rows["ticker"], rows["side"])]
            out.append(rows.assign(began=began, today=today))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["ticker", "h", "side", "move", "was", "page", "began", "today"])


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


def ready(W, t: str, side: int, h: int, report_in: float) -> str:
    """The readiness of a stock that is on the page without being a new or running opportunity."""
    i = np.array([W.T - 1])
    return RD.STATES[int(RD.look(W, i, i, np.array([W.pos[t]]), side, h, np.array([report_in]))["state"][0])]


def why_not(r: dict, e: dict | None, cover: float, hard: bool, doubt: bool) -> list[str]:
    """What keeps a lead from the next class."""
    c = r["class"]
    if c == B.OBSERVE:
        return [x for x, m in (("A price day of the last three months is doubtful", doubt), ("fewer than two engines are strong for it", r["yes"] < 2), ("an engine is strong against it", r["no"] > 0), ("too few facts are known", cover < B.COVER)) if m]
    if c == B.RESEARCH:
        return [x for x, m in (("past cases of this very strategy did not make money after costs in both periods", not B.paid(e)), ("it has already run", not r["near"]), ("its shares are probably hard to borrow", hard)) if m]
    return ["its past gains could be luck" if not (e or {}).get("proven") else "", "its forward test has no 20 finished evenings yet"] if c == B.PAPER else []


def run(data_dir: str, now: dt.datetime | None = None) -> dict | None:
    warnings.filterwarnings("ignore")
    from precompute_plan import in_time
    t0, now, root, study, trades = time.time(), now or dt.datetime.now(dt.timezone.utc), Path(data_dir, "opportunity"), SD.shipped(), TS.shipped()
    if not study or not trades:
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
    z, seen, swing, W_ = look(D, day, quant, study)                                  # after trust(): the prices a trade may meet know which records prove nothing
    sessions, res = list(D.I), pd.read_parquet(root / "quant/results.parquet") if (root / "quant/results.parquet").exists() else pd.DataFrame()
    bench = pd.read_parquet(root / "quant/bench.parquet") if (root / "quant/bench.parquet").exists() else None
    desk, seen_, events_ = home / "paper", PT.read(home / "paper/seen"), PT.read(home / "paper/events")
    before = [] if events_ is None else PT.judge(seen_, events_[events_["known_on"] < as_of], sessions, F.ENOUGH)     # as it stood before tonight: a second run must give the same classes
    mains = {m.id for m in (main_plan(trades, w, h) for w in ("buy", "short") for h in F.HOLDS)}
    by = {r["strategy"]: r for r in before if r["plan"] in mains}
    q = leads(z, swing, study, trades, report, doubt, by)
    price = dict(zip(D.cols, D.raw.iloc[-1].astype(float)))
    one, rate, rate_hard = (pd.Series(f, z.index) for f in (X.one_way(z["dollars"], z["vol_21"]), X.borrow_rate(z["si"], z["dollars"]), X.borrow_hard(z["si"], z["dollars"])))
    there = pd.Series(np.array(X.WORDS)[X.availability(z["si"], z["dollars"])], z.index)
    fee = lambda t, side, h, r=rate: float(2 * one[t] + (r[t] * h / X.YEAR if side == "short" else 0.0))
    plan = [P.tonight(price[r.ticker], float(swing[r.ticker]), 1 if r.side == "buy" else -1, int(r.h), fee(r.ticker, r.side, r.h)) for r in q.itertuples()]
    for k in ("entry", "stop", "target", "risk", "gain", "cost", "ratio"):
        q[k] = [p[k] for p in plan]
    q["swing"], q["close"] = q["ticker"].map(swing).astype(float), q["ticker"].map(price).astype(float)
    sec = pd.read_parquet(Path(data_dir, "securities.parquet"), columns=["ticker", "name", "industry", "sector"]).drop_duplicates("ticker").set_index("ticker")
    q["industry"], q["sector"] = q["ticker"].map(sec["industry"]), q["ticker"].map(sec["sector"])
    for k in ("dollars", "vol_21", "si"):
        q[k] = q["ticker"].map(z[k]).astype(float)
    q["sd"], q["market"] = q["swing"], intel["market"]["state"]
    show = []
    for (k, w), g in q.assign(rank_=q["class"].map(ORDER)).sort_values(["rank_", "order"], ascending=[True, False]).groupby(["kind", "side"], sort=False):
        if k != "watch":
            g = g[g["class"].ne(B.OBSERVE)]
        show.append(g.drop_duplicates("ticker").head(SHOWN))
    show = pd.concat(show) if show else q.iloc[:0]
    q["shown"] = q.index.isin(show.index)
    # written once, before the next open; a second run shows the same evening
    lines, f = home / "evenings.jsonl", home / f"engines/{as_of}.parquet"
    book, picked = had["leads"], had["picks"]
    if not late:
        if not f.exists():
            save(z[[*[f"{k}_{a}" for k in E.NAMES for a in E.OUT], "average", "count", *[f"learned_{h}" for h in F.HOLDS], *[f"large_{h}" for h in F.HOLDS], *[f"{c}_{u}_state" for c in CATS for u in ("up", "dn")]]].rename_axis("ticker").reset_index(), f)
        if book is None or as_of not in set(book["as_of"]):
            new = q.assign(as_of=as_of, recorded_at=stamp, way=study["way"])
            book = new if book is None else pd.concat([book, new], ignore_index=True)
            save(book, paths["leads"])
            picked = F.add(had["picks"], lists(z, q, as_of), stamp)
            save(picked, paths["picks"])
            J.note(lines, {"as_of": as_of, "stocks": len(z), "leads": len(q), **{c: int(q["class"].eq(c).sum()) for c in ORDER}, "code": {k: J.sha((ROOT / "src/barstore" / k).read_bytes()) for k in CODE}, "study": J.sha((ROOT / "src/barstore/alpha/study.json").read_bytes()),
                           "engines": J.sha(f.read_bytes()), "list": J.sha(new.drop(columns=["recorded_at"]).to_json().encode()), "prices": J.versions(D, None)["prices"]}, stamp)
        PT._once(up.loc[up["ticker"].isin(z.index), ["ticker", "report_date", "timing"]].astype(str).reset_index(drop=True), home / f"reports/{as_of}.parquet")
    judged = F.judge(picked, res, sessions, bench) if picked is not None and len(picked) else []
    raw = (D.raw / D.c).where(D.o.notna()).ffill().bfill().to_numpy(float)
    pt = PT.night(desk, W_, q[q["kind"].ne("watch")], as_of, stamp, late, raw, J.sha("".join((ROOT / "src/barstore" / k).read_text() for k in CODE).encode()))
    record = PT.judge(pt["seen"][~pt["seen"]["reconstructed"]] if len(pt["seen"]) else None, pt["events"], sessions, F.ENOUGH) if pt["events"] is not None else []
    stand, ends = pt["stand"], endings(W_, pt["seen"], pt["stand"], had["ends"], as_of)
    moves = misses(D, book if book is not None else pd.DataFrame(columns=["as_of", "side", "ticker", "class"]), home, had["moves"], as_of)
    for k, x in (("ends", ends), ("moves", moves)):
        if len(x):
            save(x, paths[k])
    # the page
    from barstore.system import rulebook
    who = named(signals, {(r["n"], r["side"]): r["grade"] for r in rulebook.RESULTS["rows"]})
    group = {g["name"]: g["state"] for g in [*intel["industries"], *intel["sectors"]]}
    cases = root / "alike.parquet"
    now_ = z.assign(**{f"{c}_up_size": z[f"{c}_up_size"] for c in W.CATEGORIES})
    like = A.similar(now_, sorted(set(show["ticker"])), pd.read_parquet(cases)) if cases.exists() and len(show) else {}
    news = news_store.load(data_dir, since=(pd.Timestamp(as_of) - pd.Timedelta(days=NEWS_DAYS)).strftime("%Y-%m-%d"))
    tags: dict[str, list[int]] = {}
    for i, x in enumerate(news["tags"]):
        for t in x:
            if t.startswith("stock:"):
                tags.setdefault(t[6:], []).append(i)
    at, rows, now_by = {t: i for i, t in enumerate(z.index)}, [], {x["strategy"]: x for x in record if x["plan"] in mains}
    ids = {tuple(x[k] for k in PT.KEY): x for x in (pt["tonight"].to_dict("records") if len(pt["tonight"]) else [])}
    alive = {x["id"]: x for x in pt["now"].to_dict("records")} if len(pt["now"]) else {}
    same = {tuple(x[k] for k in PT.KEY): x for x in alive.values()}                      # one that does not qualify tonight may still be running
    trade = {x["id"]: x for x in stand.to_dict("records")} if len(stand) else {}
    first_close = pt["seen"].set_index("id")["close"].to_dict() if len(pt["seen"]) and "close" in pt["seen"] else {}
    made = pt["events"][pt["events"]["what"].eq("opened")].set_index(["id", "plan"])["price"].to_dict() if pt["events"] is not None else {}
    third = q[q["open"]].groupby(["h", "side"])["vol_21"].rank(pct=True).clip(upper=.999).mul(3).apply(np.floor)
    third = dict(zip(zip(q.loc[third.index, "ticker"], q.loc[third.index, "side"], q.loc[third.index, "h"]), third))
    also = q.groupby(["ticker", "side"])["kind"].agg(lambda x: list(dict.fromkeys(x))).to_dict()
    for r in show.to_dict("records"):
        t, h, s = r["ticker"], int(r["h"]), 1 if r["side"] == "buy" else -1
        a, key, mine = z.loc[t], f"{r['kind']}|{r['side']}|{h}", who.get(t, [])
        e, me = trades["evidence"].get(key), tuple(r[k] for k in PT.KEY)
        one_ = ids.get(me) or same.get(me) or {}
        mind, tr, plan_ = alive.get(one_.get("id"), {}), trade.get(one_.get("id")), R.plan(r["main"])
        since_ = one_.get("first")
        wish = pd.DataFrame({"side": [s], "vol_21": [a["vol_21"]], "away": [float(P.distances(float(swing[t]), h)[0])]})
        agree, differ = [x for x in mine if x["side"] == r["side"]], [x for x in mine if x["side"] != r["side"]]
        yes, no = words(r, a, seen, at[t], group, agree, differ, intel["market"]["state"])
        u, cat = "up" if s > 0 else "dn", B.WAVE[h]
        like_ = like.get(t)
        story = catalysts(t, sec["name"].get(t), day.loc[t].to_dict(), sessions, upcoming, news.iloc[tags.get(t, [])].sort_values("at", ascending=False))
        rows.append({k: r[k] for k in ("ticker", "side", "kind", "h", "class", "place", "close", "industry", "near")} | {
            "name": sec["name"].get(t), "sector": sec["sector"].get(t), "group": group.get(r["industry"]), "persona": Y.PERSONA[h], "also": [k for k in also[(t, r["side"])] if k != r["kind"]],
            "wave": {"type": B.TYPES[h], "state": B.STATES[int(r["state"])], "sessions": int(a[f"{cat}_{u}_days"]), "travelled": float(a[f"{cat}_{u}_size"])},
            "engines": {k: {"place": 50 + 100 * s * float(np.nan_to_num(a[f"{k}_dir"])), "cover": float(a[f"{k}_cover"]), "run": int(s * a[f"{k}_run"]), "gain": 100 * s * float(np.nan_to_num(a[f"{k}_gain"]))} for k in E.NAMES},
            "large": 100 * float(a[f"large_{h}"]), "cover": float(U.coverage(z.loc[[t]])[0]), "for": yes, "against": no, "why_not": [x for x in why_not(r, e, float(U.coverage(z.loc[[t]])[0]), there[t] == X.WORDS[X.HARD], t in doubt) if x],
            "plan": P.tonight(price[t], float(swing[t]), s, h, fee(t, r["side"], h)) | ({"borrow": float(rate[t]), "borrow_hard": float(rate_hard[t]), "available": there[t]} if s < 0 else {}), "dollars": float(a["dollars"]), "swing": float(swing[t]), "id": one_.get("id"), "first": since_, "rebuilt": bool(mind.get("reconstructed", False)), "until": PL.sessions_after(since_ or as_of, h), "strategy": r["strategy"], "open": bool(r["open"]),
            "ready": mind.get("state") or ready(W_, t, s, h, r["report_in"]), "change": mind.get("change", "new"), "why_changed": mind.get("why"), "order": PT.order(plan_, s, h, price[t], float(swing[t]), max(int(PT.EQUITY * PT.EACH // price[t]), 1), PL.sessions_after(as_of, 1)) | {"words": plan_.words()},
            "sizes": {k: round(float(PF.wish(k, wish, PF.Limits())[0]), 4) for k in R.SIZES}, "range": RG.tonight(trades, r["kind"], r["side"], h, third.get((t, r["side"], h)), float(swing[t]), price[t]),
            "paper": None if tr is None or since_ == as_of else {"status": TF.ENTRY[tr["entry"]] if tr["entry"] != TF.OPENED else TF.EXIT[tr["how"]], "signal": first_close.get(one_["id"]), "fill": made.get((one_["id"], r["main"])), "ret": None if tr["entry"] != TF.OPENED or not np.isfinite(tr["ret"]) else float(tr["ret"]), "days": int(tr["days"])},
            "catalysts": story, "report": upcoming.get(t, {}).get("date"), "strategies": [x["name"] for x in agree[:4]], "alike": like_ and {"cases": like_["cases"], "h": (k_ := "21" if h <= 21 else "63"), **like_["holds"][k_], "closest": like_["closest"][:3]},
            "forward": (fr := now_by.get(r["strategy"])) and {k: fr.get(k) for k in ("evenings", "over", "seen", "opened", "open", "closed", "expired", "no_result", "net", "low", "high")}})
    alive_ = pt["now"]
    name = lambda x: {"name": sec["name"].get(x["ticker"]), **{k: x[k] for k in ("id", "ticker", "side", "kind", "h", "first")}}
    fresh = pt["fresh"][pt["fresh"]["plan"].isin(mains)]
    facts = pt["seen"].set_index("id")[["ticker", "side", "kind", "h", "first"]].to_dict("index") if len(pt["seen"]) else {}
    gone = [name({"id": x["id"], **facts[x["id"]]}) | {"what": x["what"], "note": x["note"], "net": x["net"]} for x in fresh[fresh["what"].isin(PT.LAST)].to_dict("records")]
    yesterday = PT.read(desk / "evenings")
    yesterday = yesterday[yesterday["as_of"] < as_of] if yesterday is not None else None
    last_ = {} if yesterday is None or yesterday.empty else yesterday[yesterday["as_of"] == yesterday["as_of"].max()].set_index("id")["change"].to_dict()
    turned = [name(x) | {k: x[k] for k in ("change", "state", "why")} for x in alive_.to_dict("records") if last_.get(x["id"], x["change"]) != x["change"] and x["change"] in ("strengthening", "weakening", "exhausted", "invalidated")] if len(alive_) else []
    count = lambda x, k: {w: {a: int(n) for a, n in x[x["side"] == w][k].value_counts().items()} for w in ("buy", "short")} if len(x) else {}
    monitor = {"changes": count(alive_, "change"), "states": count(alive_[alive_["open"].astype(bool)] if len(alive_) else alive_, "state"), "alive": {w: int((alive_["side"] == w).sum()) if len(alive_) else 0 for w in ("buy", "short")}, "turned": sorted(turned, key=lambda x: x["change"])[:40], "turned_all": len(turned), "expired": gone[:40], "expired_all": len(gone)}
    o = q[q["open"]]
    unique = {w: {"stocks": int(o.loc[o["side"] == w, "ticker"].nunique()), "records": int((o["side"] == w).sum())} for w in ("buy", "short")} | {"stocks": int(o["ticker"].nunique()), "records": len(o)}
    total = lambda rows_: {k: sum(x[k] for x in rows_) for k in ("seen", "opened", "open", "closed", "expired", "no_result")}
    shadow = [{"plan": R.plan(m).words(), "main": m in mains, "side": w, **total(g)} for m in dict.fromkeys([*mains, *[x["plan"] for x in record]]) for w in ("buy", "short") if (g := [x for x in record if x["plan"] == m and x["side"] == w])]
    money = {}
    for w, s_ in (("buy", 1), ("short", -1)):                                # two accounts: a shadow never uses their money
        if len(stand) and (stand["side"] == s_).any():
            x = stand[stand["side"] == s_]
            d = PT.account(W_, pt["seen"][pt["seen"]["id"].isin(x["id"])].assign(t=lambda v: v["first"].map(W_.day)), x)
            if d is not None and len(d):
                spy = W_["spy_c"]
                money[w] = {"start": str(d.index[0]), "equity": round(float(d["equity"].iloc[-1])), "fall": round(float((d["equity"] / d["equity"].cummax() - 1).min()), 5), "held": int(d["held"].iloc[-1]), "spy": round(float(PT.EQUITY * spy[-1] / spy[W_.day[str(d.index[0])]]))}
    m = moves[moves["today"] == as_of] if len(moves) else moves
    caught = [{"h": int(h), "side": w, "moves": len(g), **{k: int(g["was"].eq(v).sum()) for k, v in (("named", "named"), ("wrong", "named the other way"), ("seen", "seen, not named"))}, "page": None if g["page"].isna().all() else int(g["page"].eq("yes").sum())} for (h, w), g in m.groupby(["h", "side"])] if len(m) else []
    counts = {k: {w: {c: int(((q["kind"] == k) & (q["side"] == w) & (q["class"] == c)).sum()) for c in ORDER} for w in ("buy", "short")} for k in B.KINDS}
    out = clean({"as_of": as_of, "trade_date": PL.sessions_after(as_of, 1), "updated": stamp, "stocks": len(z), "market": {k: intel["market"][k] for k in ("state", "since", "sessions")}, "rows": rows, "counts": counts, "kinds": {k: {"name": v[0], "why": v[2]} for k, v in B.KINDS.items()},
                 "classes": B.CLASSES, "engines": {k: {"name": e.name, "idea": e.idea, "h": e.horizon, "fails": e.fails} for k, e in E.ENGINES.items()}, "way": study["way"], "monitor": monitor, "unique": unique, "readiness": RD.WORDS, "size_words": R.SIZES, "begin": PT.EQUITY, "paper": {"rows": [x for x in record if x["plan"] in mains], "plans": shadow, "money": money, "whole": PT.unbroken(desk), "evenings": len(PT.log(desk / "evenings.jsonl"))}, "caught": caught, "reasons": LS.tally(ends) if len(ends) else [], "reason_words": LS.REASONS, "evidence_of": trades["made"], "promote": LS.PROMOTE,
                 "record": [r for r in judged if not r["score"].startswith("class observation")], "needed": F.ENOUGH, "evenings": 0 if picked is None else int(picked["as_of"].nunique()), "since": None if picked is None else str(picked["as_of"].min()), "whole": J.whole(lines)})
    (root / "board.json.tmp").write_text(json.dumps(out, allow_nan=False, separators=(",", ":")))
    os.replace(root / "board.json.tmp", root / "board.json")
    print(f"board {as_of}: {len(z)} stocks, {len(q)} leads ({', '.join(f'{int(q['class'].eq(c).sum())} {c}' for c in ORDER)}), {len(rows)} shown; {out['evenings']} evenings kept; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", str(ROOT / "data")))
