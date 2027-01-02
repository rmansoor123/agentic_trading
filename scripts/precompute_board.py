"""The opportunity board, every evening after the predictions. No API calls. Rules: src/barstore/alpha/, docs/research/2027-01-01-phase-5-1-and-6-rules.md, 2027-01-01-phase-6-1-and-7-rules.md, 2027-01-01-phase-7-1-and-8-rules.md.
  data/opportunity/board/engines/DAY.parquet    what the four engines and their combinations said about every stock, written once, before the next open
  data/opportunity/board/{leads,picks,ends,moves}.parquet, evenings.jsonl    the leads with their plans; the lists followed in the forward test; how leads ended; large moves and whether the board had them
  data/opportunity/board/paper/{seen,evenings,events}/DAY.parquet, evenings.jsonl    the paper trades (trade/paper.py): new opportunities, how each one alive stands, what became of the orders. Each written once
  data/opportunity/board/paper/accounts/        the book of the simulated accounts (trade/ledger.py): only ever added to
  data/opportunity/board/paper/shadow/          the five frozen momentum accounts of phase 9 (trade/shadow.py), written once an evening
  data/opportunity/board/regimes/DAY.parquet    each stock's form, strength, turns and group as known that evening (regime/tonight.py)
  data/opportunity/board/reports/DAY.parquet    the dates on which companies were expected to report, as known that evening
  data/opportunity/board.json                   the page

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_board.py"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import traceback
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from barstore import news_store, plan as PL  # noqa: E402
from barstore.alpha import board as B, engines as E, fusion as U, lessons as LS, plans as P, rank as K, study as SD  # noqa: E402
from barstore.intel import answers as A, forward as J, lifecycle as W  # noqa: E402
from barstore.lab import doubts, execution as X  # noqa: E402
from barstore.quant import factors as Q, forward as F, model as L, study as Y, waves as V  # noqa: E402
from barstore.regime import stock as GS, suit as SU, tonight as GT  # noqa: E402
from barstore.trade import commit as TC, desk as DK, versions as VS, risk as RK, shadow as SH, follow as TF, ledger as LG, paper as PT, portfolio as PF, promote as PM, qualify as QF, ranges as RG, readiness as RD, rules as R, study as TS  # noqa: E402
from barstore.trade.world import World  # noqa: E402
from precompute_intel import NEWS_DAYS, catalysts, named, sessions_between  # noqa: E402
from precompute_journal import RECENT, clean, evening  # noqa: E402
from precompute_quant import kept, save  # noqa: E402

SHOWN, LEAST = 6, 50                                    # opportunities shown for each category and side; cases before a past average is shown
CATS = ("micro", "short", "medium")
CODE = ("alpha/engines.py", "alpha/fusion.py", "alpha/board.py", "alpha/plans.py", "opportunity/outcomes.py", "intel/lifecycle.py", "lab/execution.py", "trade/rules.py", "trade/follow.py", "trade/qualify.py", "trade/readiness.py", "trade/paper.py", "trade/world.py",
        "trade/ledger.py", "trade/commit.py", "trade/portfolio.py", "trade/promote.py", "alpha/rank.py", "regime/market.py", "regime/groups.py", "regime/stock.py", "regime/suit.py", "regime/tonight.py")
ORDER = K.CLASS
FACTS = ("ahead", "ahead_21", "own", "faster", "quiet", "buying", "half", "month", "quarter")          # of regime/stock.py, shown with a lead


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


def why_not(r: dict, e: dict | None, cover: float, hard: bool, doubt: bool, checks: list[dict]) -> list[str]:
    """What keeps a lead from the next class. checks: trade/promote.py, for its exact strategy."""
    c = r["class"]
    if c == B.OBSERVE:
        return [x for x, m in (("A price day of the last three months is doubtful", doubt), ("fewer than two engines are strong for it", r["yes"] < 2), ("an engine is strong against it", r["no"] > 0), ("too few facts are known", cover < B.COVER)) if m]
    if c == B.RESEARCH:
        return [x for x, m in (("past cases of this very strategy did not make money after costs in both periods", not B.paid(e)), ("it has already run", not r["near"]), ("its shares are probably hard to borrow", hard)) if m]
    if c != B.PAPER:
        return []
    luck, rest = [x for x in checks if x["what"] == PM.PAST], [x for x in checks if x["what"] != PM.PAST]
    return [x for x, m in (("its past gain could be luck", not all(x["ok"] for x in luck)), (f"its paper trades meet {sum(x['ok'] for x in rest)} of the {len(rest)} lines needed", not all(x["ok"] for x in rest))) if m]


def promotion(trades: dict, seen: pd.DataFrame | None, events: pd.DataFrame | None, world: World, strategies: list[str]) -> dict[str, list[dict]]:
    """{strategy: the checklist for `validated`}, from what was written down before tonight. Its account is worked out only when every other line is met."""
    past, out, none = {e["strategy"]: e for e in trades["evidence"].values()}, {}, pd.DataFrame(columns=PT.EVENT)
    for y in dict.fromkeys(strategies):
        rec, m = PM.record(seen, none if events is None else events, list(world.days), y, VS.text()), None
        if PM.nearly(past.get(y), rec):
            x = seen[seen["strategy"].eq(y) & seen["versions"].eq(VS.text())].assign(t=lambda v: v["first"].map(world.day), word=lambda v: v["side"], side=lambda v: v["side"].map(LG.SIDE))
            st = PT.standing(world, x, R.plan(x["main"].iloc[0])).merge(x[["id", "order", "sector", "dollars", "vol_21", "si", "sd"]], on="id")
            m = PM.money(world, st, pd.Series(world["spy_c"], world.days).pct_change())
        out[y] = PM.checks(past.get(y), rec, m)
    return out


def standing_now(q: pd.DataFrame, had: pd.DataFrame | None, world: World, as_of: str) -> list[str]:
    """How ready each of tonight's rows is, judged from the evening it was first seen."""
    t, out = world.day[as_of], np.zeros(len(q), int)
    first = PT.identify(q, had[had["ticker"].isin(world.pos) & had["first"].isin(world.day)] if had is not None else None, world.day, as_of)["first"].map(world.day).to_numpy(int)
    for (h, w), i in q.reset_index(drop=True).groupby(["h", "side"]).indices.items():
        g = q.iloc[i]
        out[i] = RD.look(world, first[i], np.full(len(i), t), np.array([world.pos[x] for x in g["ticker"]]), LG.SIDE[w], int(h), g["report_in"].to_numpy(float))["state"]
    return [RD.STATES[k] for k in out]


def shadows(data_dir: str, root: Path, home: Path, D, W_: World, quant_of, z: pd.DataFrame, sec: pd.DataFrame, as_of: str, stamp: str, late: bool) -> dict:
    """One evening of the five frozen momentum accounts, and how they stand."""
    seed_ = root / "shadow_seed"
    if not (seed_ / "seed.json").exists():
        return {}
    seed = json.loads((seed_ / "seed.json").read_text()) | {k: pd.read_parquet(seed_ / f"{k}.parquet") for k in ("state", "money")}
    done = TC.log(home)
    was = done[-1]["as_of"] if done else seed["as_of"]
    if was < as_of:
        days = [str(d) for d in D.I if was < str(d) <= as_of]
        scores = {d: quant_of(d)[["momentum", "beta", "si"]] for d in days if (root / f"quant/scores/{d}.parquet").exists()}
        M = SH.market(D, W_, scores, sec[["sector"]], back=60 + sum(str(d) >= (done[0]["as_of"] if done else seed["as_of"]) for d in D.I))
        cols = M.names[:-1]
        pair = SH.partners(M, pd.Series(cols).map(sec["industry"]).to_numpy(object), z["cap"].reindex(cols).to_numpy(float))
        SH.night(home, M, pair, seed, as_of, stamp, late, J.sha(b"".join((ROOT / "src/barstore" / k).read_bytes() for k in ("book/account.py", "trade/shadow.py", "lab/execution.py"))))
    return SH.summary(home)


def instructions(events: pd.DataFrame | None) -> dict[tuple, dict]:
    """{(opportunity, plan): the order as it was written down on its first evening}."""
    x = events[events["what"].eq("order")].drop_duplicates(["id", "plan"]) if events is not None else []
    return {(r["id"], r["plan"]): {**json.loads(r["note"]), "until": None, "shares": int(r["shares"]), "written": r["session"], "signal": r["price"]} for r in x.to_dict("records")} if len(x) else {}


def turning(reg: dict, z: pd.DataFrame, study: dict, names: pd.Series) -> list[dict]:
    """Stocks that began to turn tonight, strongest engines first, with what became of past ones. Each is a thing to watch, not a trade: none of these turns has beaten like stocks in the past."""
    s, out = reg["stocks"], []
    for k, (name, now_) in {**{n: (v[0], v[2]) for n, v in GS.TURNS.items()}, "group": ("Weak group to emerging", "")}.items():
        g, old = s[s[f"turn_{k}"].eq(0)], study.get("turns", {}).get(k)
        g = g.assign(_o=z["average"].reindex(g.index)).sort_values("_o", ascending=False, kind="stable")
        out.append({"turn": k, "name": name, "confirmed_by": now_, "count": len(g), "stocks": [{"ticker": t, "name": names.get(t), "group": r["group_name"], **{c: float(r[c]) for c in ("half", "month", "ahead")}} for t, r in g.head(SHOWN + 2).iterrows()],
                    "past": old and {p: {c: old[p][c] for c in ("cases", "confirmed", "lead", "matched")} for p in ("early", "late")}})
    return out


def run(data_dir: str, now: dt.datetime | None = None) -> dict | None:
    warnings.filterwarnings("ignore")
    from precompute_plan import in_time
    t0, now, root, study, trades = time.time(), now or dt.datetime.now(dt.timezone.utc), Path(data_dir, "opportunity"), SD.shipped(), TS.shipped()
    if not study or not trades:
        print("no study shipped yet")
        return None
    home = root / "board"
    (home / "engines").mkdir(parents=True, exist_ok=True)
    missing: list[str] = []

    def js(p, what):
        try:
            return json.loads(Path(p).read_text())
        except (OSError, ValueError):
            missing.append(what)
            return {}
    signals, intel = js(Path(data_dir, "strategy_signals.json"), "the named strategies"), js(root / "intel.json", "the state of industries")
    as_of = signals.get("as_of") or max(p.stem for p in (root / "quant/scores").glob("*.parquet"))
    if intel and intel.get("as_of", as_of) != as_of:
        missing.append(f"the state of industries (it is from {intel['as_of']})")
        intel = {}
    day, D = evening(data_dir, str(root), as_of)
    day = day[day.index.isin(D.pos)]
    quant = kept(root / "quant", as_of).reindex(day.index)

    def clock():
        """(time, too late?) at this moment. This run takes minutes: what was in time at its start may not be when it writes. Three minutes before the open nothing new is written any more."""
        at = now + dt.timedelta(seconds=time.time() - t0)
        return at.isoformat(timespec="seconds"), not in_time(as_of, at + dt.timedelta(minutes=3), PL.sessions_after(as_of, 1))
    stamp, _ = clock()
    paths = {k: home / f"{k}.parquet" for k in ("leads", "picks", "ends", "moves")}
    had = {k: pd.read_parquet(p) if p.exists() else None for k, p in paths.items()}
    up = Path(data_dir, "earnings_upcoming.parquet")
    if not up.exists():
        missing.append("the coming earnings reports")
    up = pd.read_parquet(up, columns=["ticker", "report_date", "timing"]) if up.exists() else pd.DataFrame({"ticker": [], "report_date": [], "timing": []}, dtype=object)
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
    trouble: list[str] = []

    def sound(what, f, other):
        """A book that does not add up is neither added to nor believed; the board is there without it and says so."""
        try:
            return f()
        except Exception as e:                                                         # noqa: BLE001
            traceback.print_exc()
            trouble.append(f"{what}: {e}")
            return other
    sessions, res = list(D.I), pd.read_parquet(root / "quant/results.parquet") if (root / "quant/results.parquet").exists() else pd.DataFrame()
    bench = pd.read_parquet(root / "quant/bench.parquet") if (root / "quant/bench.parquet").exists() else None
    desk = home / "paper"
    seen_, events_ = sound("The paper trades", lambda: (PT.read(home / "paper/seen"), PT.read(home / "paper/events")), (None, None))
    mains = {m.id for m in (main_plan(trades, w, h) for w in ("buy", "short") for h in F.HOLDS)}
    lists_ = [R.strategy(k, w, h, main_plan(trades, w, h)) for k, v in B.KINDS.items() for h in v[1] for w in ("buy", "short")]
    checks = promotion(trades, seen_, None if events_ is None else events_[events_["known_on"] < as_of], W_, lists_)            # as it stood before tonight: a second run must give the same classes
    by = {y: {"strategy": y, "passed": PM.passed(c), "allowed": PM.AUTOMATIC} for y, c in checks.items()}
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
    # the regimes of tonight. The board is there without them, and says so
    study8, reg = SU.shipped(), None
    try:
        reg = GT.read(D, z, swing)
    except Exception:                                                                  # noqa: BLE001: whatever is wrong with this layer must not take the opportunities away
        traceback.print_exc()
        missing.append("market, group and stock regimes")
    mk = intel["market"] if intel else {"state": reg["market"]["state"] if reg else "not known", "since": as_of, "sessions": reg["market"]["sessions"] if reg else 0}
    q["sd"], q["market"] = q["swing"], mk["state"]
    q["ready"] = standing_now(q, sound("The paper trades", lambda: PT.past(home / "paper"), None), W_, as_of)
    conditions = [[] for _ in range(len(q))]
    if reg:
        facts_ = reg["stocks"].to_dict("index")
        conditions = [SU.meets(study8, x.kind, x.side, int(x.h), facts_[x.ticker]) for x in q.itertuples()]
        q["regime"], q["group_regime"], q["form"] = reg["market"]["state"], q["ticker"].map(reg["stocks"]["group_name"]), [GS.FORMS[int(facts_[t]["form"])] for t in q["ticker"]]
    q["usable"] = [0 if not (u := [c["met"] for c in v if c["usable"]]) else 1 if all(u) else -1 for v in conditions]
    pos = K.rank(q)[["rank", "of", "above", "below", "why"]].rename(columns={"why": "why_rank"})
    q = q.join(pos)
    q["shown"], q["versions"] = K.shown(q, SHOWN), VS.text()
    show, met = q[q["shown"]], {(x.ticker, x.side, x.kind, x.h): c for x, c in zip(q.itertuples(), conditions)}
    # written once, before the next open; a second run shows the same evening
    lines, f = home / "evenings.jsonl", home / f"engines/{as_of}.parquet"
    book, picked = had["leads"], had["picks"]
    stamp, late = clock()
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
        if reg:
            PT._once(reg["stocks"].rename_axis("ticker").reset_index(), home / f"regimes/{as_of}.parquet")
        PT._once(up.loc[up["ticker"].isin(z.index), ["ticker", "report_date", "timing"]].astype(str).reset_index(drop=True), home / f"reports/{as_of}.parquet")
    judged = F.judge(picked, res, sessions, bench) if picked is not None and len(picked) else []
    raw = (D.raw / D.c).where(D.o.notna()).ffill().bfill().to_numpy(float)
    code_ = J.sha("".join((ROOT / "src/barstore" / k).read_text() for k in CODE).encode())
    none_ = {"seen": pd.DataFrame(), "now": pd.DataFrame(), "events": None, "stand": pd.DataFrame(), "fresh": pd.DataFrame(columns=PT.EVENT), "tonight": q.iloc[:0].assign(id="", first="")}
    pt = sound("The paper trades", lambda: PT.night(desk, W_, q[q["kind"].ne("watch")], as_of, *clock(), raw, code_), none_)
    written = pt["seen"][~pt["seen"]["reconstructed"].astype(bool)] if len(pt["seen"]) else pd.DataFrame(columns=LG.FACTS)
    if pt is not none_:                                                                    # without the journal nobody knows what is new
        sound("The simulated accounts", lambda: LG.night(desk / "accounts", W_, written, as_of, *clock(), raw, code_), None)
    followed = sound("The frozen momentum accounts", lambda: shadows(data_dir, root, desk / "shadow", D, W_, lambda d: kept(root / "quant", d), z, sec, as_of, *clock()), {})
    place_ = lambda c: z[c].rank(pct=True)
    facts_of = pd.DataFrame({"sector": z.index.map(sec["sector"]), "industry": z.index.map(sec["industry"]), "dollars": z["dollars"].to_numpy(float), "vol_21": z["vol_21"].to_numpy(float), "report": report}, z.index)
    stress = root / "stress.parquet"
    book_ = sound("The risk of the accounts", lambda: DK.accounts(desk / "accounts", D, facts_of, pd.DataFrame({"momentum": place_("momentum"), "size": place_("cap"), "swings": place_("vol_21")}), pd.read_parquet(stress).set_index("ticker") if stress.exists() else None), {"r": None})
    did = sound("The risk of the accounts", lambda: DK.done_with(desk / "accounts"), {})
    own_ = written["versions"].eq(VS.text()) if "versions" in written else pd.Series(False, written.index)
    record, older = ([] if pt["events"] is None or x.empty else PT.judge(x, pt["events"], sessions, F.ENOUGH) for x in (written[own_], written[~own_]))       # records of other versions are shown, never counted together
    stand, ends = pt["stand"], endings(W_, pt["seen"], pt["stand"], had["ends"], as_of)
    moves = misses(D, book if book is not None else pd.DataFrame(columns=["as_of", "side", "ticker", "class"]), home, had["moves"], as_of)
    for k, x in (("ends", ends), ("moves", moves)):
        if len(x):
            save(x, paths[k])
    # the page
    from barstore.system import rulebook
    who = named(signals, {(r["n"], r["side"]): r["grade"] for r in rulebook.RESULTS["rows"]}) if signals else {}
    group = {g["name"]: g["state"] for g in [*intel["industries"], *intel["sectors"]]} if intel else {}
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
    given = instructions(pt["events"])
    filled = pt["events"][pt["events"]["what"].eq("opened")].set_index(["id", "plan"])["session"].to_dict() if pt["events"] is not None else {}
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
        yes, no = words(r, a, seen, at[t], group, agree, differ, mk["state"])
        u, cat = "up" if s > 0 else "dn", B.WAVE[h]
        f8 = reg["stocks"].loc[t] if reg else None
        like8 = SU.past(study8, r["kind"], r["side"], h, reg["market"]["state"], f8["group_name"]) if reg else []
        no += [f"Lost money in both past periods when {'the market was' if c['what'] == 'market' else 'its group was'} {c['state']}, as now" for c in like8 if c["poor"]]
        was_, next_ = given.get((one_.get("id"), r["main"])), PT.order(plan_, s, h, price[t], float(swing[t]), max(int(PT.EQUITY * PT.EACH // price[t]), 1), PL.sessions_after(as_of, 1))
        like_ = like.get(t)
        story = catalysts(t, sec["name"].get(t), day.loc[t].to_dict(), sessions, upcoming, news.iloc[tags.get(t, [])].sort_values("at", ascending=False))
        rows.append({k: r[k] for k in ("ticker", "side", "kind", "h", "class", "place", "close", "industry", "near")} | {
            "name": sec["name"].get(t), "sector": sec["sector"].get(t), "group": group.get(r["industry"]), "persona": Y.PERSONA[h], "also": [k for k in also[(t, r["side"])] if k != r["kind"]],
            "wave": {"type": B.TYPES[h], "state": B.STATES[int(r["state"])], "sessions": int(a[f"{cat}_{u}_days"]), "travelled": float(a[f"{cat}_{u}_size"])},
            "engines": {k: {"place": 50 + 100 * s * float(np.nan_to_num(a[f"{k}_dir"])), "cover": float(a[f"{k}_cover"]), "run": int(s * a[f"{k}_run"]), "gain": 100 * s * float(np.nan_to_num(a[f"{k}_gain"]))} for k in E.NAMES},
            "large": 100 * float(a[f"large_{h}"]), "cover": float(U.coverage(z.loc[[t]])[0]), "for": yes, "against": no, "why_not": [x for x in why_not(r, e, float(U.coverage(z.loc[[t]])[0]), there[t] == X.WORDS[X.HARD], t in doubt, checks.get(r["strategy"], [])) if x],
            "plan": P.tonight(price[t], float(swing[t]), s, h, fee(t, r["side"], h)) | ({"borrow": float(rate[t]), "borrow_hard": float(rate_hard[t]), "available": there[t]} if s < 0 else {}), "dollars": float(a["dollars"]), "swing": float(swing[t]), "id": one_.get("id"), "first": since_, "rebuilt": bool(mind.get("reconstructed", False)), "until": PL.sessions_after(since_ or as_of, h), "strategy": r["strategy"], "open": bool(r["open"]),
            "ready": mind.get("state") or r["ready"], "change": mind.get("change", "new"), "why_changed": mind.get("why"), "order": (next_ if was_ is None else was_ | {"until": PL.sessions_after(was_["written"], 1)}) | {"words": plan_.words(), "original": was_ is not None}, "next_order": next_,
            "view": K.view(mind.get("state") or r["ready"], r["kind"]), "rank": int(r["rank"]), "of": int(r["of"]), "why_rank": r["why_rank"], "conditions": met[me], "like_now": like8,
            "regime": f8 is not None and {"group": f8["group_name"], "form": GS.FORMS[int(f8["form"])], "turns": [n for n in (*GS.TURNS, "group") if np.isfinite(f8[f"turn_{n}"])], **{k: bool(f8[k]) if k == "faster" else float(f8[k]) for k in FACTS}} or None,
            "sizes": {k: round(float(PF.wish(k, wish, PF.Limits())[0]), 4) for k in R.SIZES}, "range": RG.tonight(trades, r["kind"], r["side"], h, third.get((t, r["side"], h)), float(swing[t]), price[t]),
            "paper": None if tr is None or since_ == as_of else {"status": TF.ENTRY[tr["entry"]] if tr["entry"] != TF.OPENED else TF.EXIT[tr["how"]], "signal": first_close.get(one_["id"]), "session": filled.get((one_["id"], r["main"])), "fill": made.get((one_["id"], r["main"])), "ret": None if tr["entry"] != TF.OPENED or not np.isfinite(tr["ret"]) else float(tr["ret"]), "days": int(tr["days"])},
            "catalysts": story, "report": upcoming.get(t, {}).get("date"), "strategies": [x["name"] for x in agree[:4]], "alike": like_ and {"cases": like_["cases"], "h": (k_ := "21" if h <= 21 else "63"), **like_["holds"][k_], "closest": like_["closest"][:3]},
            "portfolio": DK.questions({"ticker": t, "side": r["side"], "class": r["class"], "ready": mind.get("state") or r["ready"], "id": one_.get("id")}, e, checks.get(r["strategy"], []), book_, facts_of, did, there[t] == X.WORDS[X.HARD], t in doubt, now_by.get(r["strategy"]), F.ENOUGH),
            "forward": (fr := now_by.get(r["strategy"])) and {k: fr.get(k) for k in ("evenings", "over", "seen", "opened", "open", "closed", "expired", "no_result", "net", "low", "high")}})
    alive_ = pt["now"]
    name = lambda x: {"name": sec["name"].get(x["ticker"]), **{k: x[k] for k in ("id", "ticker", "side", "kind", "h", "first")}}
    fresh = pt["fresh"][pt["fresh"]["plan"].isin(mains)]
    facts = pt["seen"].set_index("id")[["ticker", "side", "kind", "h", "first"]].to_dict("index") if len(pt["seen"]) else {}
    gone = [name({"id": x["id"], **facts[x["id"]]}) | {"what": x["what"], "note": x["note"], "net": x["net"]} for x in fresh[fresh["what"].isin(PT.LAST)].to_dict("records")]
    yesterday = sound("The paper trades", lambda: PT.read(desk / "evenings"), None)
    yesterday = yesterday[yesterday["as_of"] < as_of] if yesterday is not None else None
    last_ = {} if yesterday is None or yesterday.empty else yesterday[yesterday["as_of"] == yesterday["as_of"].max()].set_index("id")["change"].to_dict()
    turned = [name(x) | {k: x[k] for k in ("change", "state", "why")} for x in alive_.to_dict("records") if last_.get(x["id"], x["change"]) != x["change"] and x["change"] in ("strengthening", "weakening", "exhausted", "invalidated")] if len(alive_) else []
    count = lambda x, k: {w: {a: int(n) for a, n in x[x["side"] == w][k].value_counts().items()} for w in ("buy", "short")} if len(x) else {}
    monitor = {"changes": count(alive_, "change"), "states": count(alive_[alive_["open"].astype(bool)] if len(alive_) else alive_, "state"), "alive": {w: int((alive_["side"] == w).sum()) if len(alive_) else 0 for w in ("buy", "short")}, "turned": sorted(turned, key=lambda x: x["change"])[:40], "turned_all": len(turned), "expired": gone[:40], "expired_all": len(gone)}
    o = q[q["open"]]
    unique = {w: {"stocks": int(o.loc[o["side"] == w, "ticker"].nunique()), "records": int((o["side"] == w).sum())} for w in ("buy", "short")} | {"stocks": int(o["ticker"].nunique()), "records": len(o)}
    total = lambda rows_: {k: sum(x[k] for x in rows_) for k in ("seen", "opened", "open", "closed", "expired", "no_result")}
    shadow = [{"plan": R.plan(m).words(), "main": m in mains, "side": w, "older": r_ is older, **total(g)} for r_ in (record, older) for m in dict.fromkeys([*mains, *[x["plan"] for x in r_]]) for w in ("buy", "short") if (g := [x for x in r_ if x["plan"] == m and x["side"] == w])]
    money = sound("The simulated accounts", lambda: LG.summary(desk / "accounts"), {})
    m = moves[moves["today"] == as_of] if len(moves) else moves
    caught = [{"h": int(h), "side": w, "moves": len(g), **{k: int(g["was"].eq(v).sum()) for k, v in (("named", "named"), ("wrong", "named the other way"), ("seen", "seen, not named"))}, "page": None if g["page"].isna().all() else int(g["page"].eq("yes").sum())} for (h, w), g in m.groupby(["h", "side"])] if len(m) else []
    written_ = sound("The paper trades", lambda: len(PT.log(desk / "evenings.jsonl")), 0)
    counts = {k: {w: {c: int(((q["kind"] == k) & (q["side"] == w) & (q["class"] == c)).sum()) for c in ORDER} for w in ("buy", "short")} for k in B.KINDS}
    out = clean({"as_of": as_of, "trade_date": PL.sessions_after(as_of, 1), "updated": stamp, "stocks": len(z), "missing": missing, "market": {k: mk[k] for k in ("state", "since", "sessions")}, "regime": reg and {k: reg[k] for k in ("market", "industries", "sectors")}, "turning": turning(reg, z, study8, sec["name"]) if reg else [], "checks": {y: c for y, c in checks.items() if y in {x["strategy"] for x in rows}}, "views": K.VIEWS,
                 "conditions_found": {"tested": len(study8.get("verdicts", {})), "usable": sum(v["usable"] for v in study8.get("verdicts", {}).values())}, "rows": rows, "counts": counts, "kinds": {k: {"name": v[0], "why": v[2]} for k, v in B.KINDS.items()},
                 "classes": B.CLASSES, "engines": {k: {"name": e.name, "idea": e.idea, "h": e.horizon, "fails": e.fails} for k, e in E.ENGINES.items()}, "way": study["way"], "monitor": monitor, "unique": unique, "readiness": RD.WORDS, "size_words": R.SIZES, "begin": PT.EQUITY, "paper": {"rows": [x | {"older": r_ is older} for r_ in (record, older) for x in r_ if x["plan"] in mains], "plans": shadow, "money": money, "whole": not trouble and not (wrong := [*PT.faults(desk), *LG.faults(desk / "accounts"), *SH.faults(desk / "shadow")]), "faults": list(dict.fromkeys([*trouble, *([] if trouble else wrong)]))[:6], "evenings": written_, "portfolio": DK.page(book_), "followed": followed}, "caught": caught, "reasons": LS.tally(ends) if len(ends) else [], "reason_words": LS.REASONS, "evidence_of": trades["made"], "promote": LS.PROMOTE,
                 "record": [r for r in judged if not r["score"].startswith("class observation")], "needed": F.ENOUGH, "evenings": 0 if picked is None else int(picked["as_of"].nunique()), "since": None if picked is None else str(picked["as_of"].min()), "whole": J.whole(lines)})
    (root / "board.json.tmp").write_text(json.dumps(out, allow_nan=False, separators=(",", ":")))
    os.replace(root / "board.json.tmp", root / "board.json")
    print(f"board {as_of}: {len(z)} stocks, {len(q)} leads ({', '.join(f'{int(q['class'].eq(c).sum())} {c}' for c in ORDER)}), {len(rows)} shown; {out['evenings']} evenings kept; {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    run(os.environ.get("BARSTORE_DATA_DIR", str(ROOT / "data")))
