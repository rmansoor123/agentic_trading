"""Every strategy of the platform with what its own tests and its own forward record say. Built every evening from the plans in code (plans.py) and from the files the studies left; nothing is measured here.
A strategy is its twelve parts. `history` is decided by tests of exactly those parts and by nothing else; tests of other plans stand under `context` with the parts in which they differ."""
from __future__ import annotations

import json
from pathlib import Path

from barstore.registry import contract as C, plans as P

HERE = Path(__file__).resolve().parents[1]
GROUPS = {"early": "2017 to 2020", "late": "2021 to 2026"}
SIDE = {1: "buy", -1: "short"}
DATA = "daily prices and volume, splits and dividends"


def _load(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def worst_of(verdicts: list[str]) -> str:
    """Several tests of one plan: the worst word counts."""
    order = (C.REJECTED, C.INCONCLUSIVE, C.RESEARCHED, C.PROMISING)
    return next((v for v in order if v in verdicts), C.UNTESTED)


BEFORE = "Measured before the volume correction of 2027-01-02: dollars traded and company size were wrong before splits (docs/PHASE_9_1_REPORT.md)."
OLD = ("src/barstore/intel/results.json", "docs/PHASE_4_1_REPORT.md", "data/lab/runs/", "docs/DECISIONS.md, 2026-12-26", "docs/DECISIONS.md, 2027-01-01 (news trades)", "data/lab (", "docs/DECISIONS.md, 2026-12-31 (older lists)")


def strategy(key: str, name: str, module: str, persona: str, h, side: str, plan: dict, tests: list[dict], hypothesis: str, rationale: str, data: str = DATA, forward: str | None = None, since: str | None = None, genuine: int = 0, rebuilt: int = 0, limits: tuple = (), history: str | None = None, **more) -> dict:
    """One line of the registry. history: only for what names no trade; otherwise the exact tests decide."""
    plan = C.plan(**plan)
    tests = [{**t, "limits": [*(t.get("limits") or []), BEFORE]} if t["source"].startswith(OLD) or t.get("before") else t for t in tests]
    exact = [{k: v for k, v in t.items() if k != "plan"} for t in tests if not C.differs(plan, C.plan(**t["plan"]))]
    context = [{k: v for k, v in t.items() if k != "plan"} | {"differs": d} for t in tests if (d := C.differs(plan, C.plan(**t["plan"])))]
    word = history or worst_of([t["verdict"] for t in exact])
    left = [*dict.fromkeys([*limits, *(x for t in exact for x in t.get("limits", []))])]
    return {"key": key, "name": name, "module": module, "persona": persona, "horizon": h, "side": side, "version": C.fingerprint(plan), "plan": plan, "hypothesis": hypothesis, "rationale": rationale, "data": data, "history": word, "history_words": C.CLASSES[word][0],
            "tests": exact, "context": context, "forward": {"class": forward, "words": forward and C.CLASSES[forward][0], "since": since, "genuine_evenings": genuine, "rebuilt_evenings": rebuilt, "rebuilt_counts": False},
            "eligibility": C.eligible(word, plan), "limits": left, "promotion": {"automatic": False, "history": []}, **more}


def unripe(s: dict) -> dict:
    """The same strategy for a stock that does not meet all its conditions tonight. The test was made only of stocks that did, so it says nothing about this one."""
    return {**s, "history": C.UNTESTED, "history_words": C.CLASSES[C.UNTESTED][0], "tests": [], "context": [*({**t, "differs": ["signal"]} for t in s["tests"]), *s["context"]], "eligibility": C.RESEARCH_ONLY}


def _written(journal: dict, days: dict[str, set]) -> dict[str, set]:
    """Source of the lead journal -> evenings on which it wrote something before the open."""
    out = {k: set(v) for k, v in days.items()}
    for r in journal.get("rows", []):
        out.setdefault(r["source"], set()).add(r["as_of"])
    return out


def _coded(days: dict[str, set]) -> list[dict]:
    out = []
    for k, s in P.STRATEGIES.items():
        d = sorted(days.get(k if k.startswith(("shadow.", "book.", "system.book")) else s["source"], ()))
        kind = P.FORWARD_OF[k]
        out.append(strategy(k, s["name"], s["module"], s["persona"], s["h"], s["side"], s["plan"], s["tests"], s["hypothesis"], s["rationale"], forward=kind if d else None, since=d[0] if d else None, genuine=len(d)))
    return out


def _rules(results: dict, now: dict, days: dict[str, set]) -> list[dict]:
    """The strategies of the library that run every evening (system/results.json)."""
    grade = {"rejected": C.REJECTED, "inconclusive": C.INCONCLUSIVE, "promising": C.INCONCLUSIVE, "under validation": C.INCONCLUSIVE, "restricted": C.RESEARCHED}
    rows, text = {(r["n"], r["side"]): r for r in results.get("traded", [])}, {(r["n"], r["side"]): r for r in now.get("rules", [])}
    out = []
    for (n, side), r in sorted(rows.items()):
        t = text.get((n, side), {})
        p = P.LEADER | {"version": "2026-12-31", "direction": side, "signal": t.get("rule", r["name"]), "exit": "as the rule says", "hold": f"{t.get('hold', 'as the rule says')} sessions", "portfolio": "all that qualify; the five most traded are written down"}
        pc = lambda v: None if v is None else round(v / 100, 5)
        test = P.T("Every trade of this rule", p, grade[r["grade"]], "src/barstore/system/results.json", periods=f"{r['since']} to 2026; every year had been looked at before", n=r["trades"], net=pc(r["net"]), ahead=pc(r["ex"]), low=pc(r["low"]), high=pc(r["high"]), worst=pc(r["worst"]), cost=pc(r["cost"]), chance_alone=r["p"], chance=r["p_all"],
                   early=pc(r["early"]), late=pc(r["late"]), limits=[*(["Companies now gone are missing before it starts."] if (r["since"] or "2014") > "2014" else []), *([f"Ahead in both halves, but {results.get('tried')} rule versions were tried; counting them, this can be luck."] if r["grade"] == "promising" else [])])
        d = sorted(days.get(r["name"], ()))
        out.append(strategy(f"rule.{n}.{side}", r["name"], "strategies", t.get("persona", "position" if (t.get("hold") or 0) > 42 else "swing"), t.get("hold"), side, p, [test], t.get("rule", r["name"]), "See the strategy library.", data="prices, statements with filing dates, reports and insider trades where the rule names them",
                            forward=C.PAPER if d else None, since=d[0] if d else None, genuine=len(d), tried=results.get("tried")))
    return out


def _setups(results: dict, days: int, since: str | None) -> list[dict]:
    """The 48 wave setups of the ranked opportunities (intel/results.json), by the exit each is judged by."""
    from barstore.intel import setups as I
    out = []
    for s in results.get("setups", []):
        side, x = SIDE[s["side"]], I.MAIN.get(s["kind"], "stop")
        r = s["exits"][x]
        p = P.LEADER | {"direction": side, "signal": f"{I.TYPES[s['kind']][0].lower()}, {s['category']} wave", "entry": "an order at the level, good for some sessions" if s["kind"] == "before" else P.OPEN, "exit": "one usual swing against it, else the end of the holding time" if x == "stop" else "the end of the holding time", "hold": f"{s['hold']} sessions", "execution": "stops filled during the day"}
        a, b = r["learn"], r["check"]
        word = C.REJECTED if a["net"] < 0 and b["net"] < 0 and a["ex"]["mean"] < 0 and b["ex"]["mean"] < 0 else C.classify(a["ex"]["mean"], b["ex"]["mean"], a["ex"]["low"], b["ex"]["low"], a["ex"]["high"], b["ex"]["high"])
        test = P.T("Every case of this setup", p, word, "src/barstore/intel/results.json", periods="2014 to 2020 and 2021 to 2026; every year had been looked at before", n=r["all"]["trades"], net=r["all"]["net"], ahead=r["all"]["ex"]["mean"], low=r["all"]["ex"]["low"], high=r["all"]["ex"]["high"], early=a["net"], late=b["net"], won=r["all"]["win"])
        out.append(strategy(f"setup.{s['category']}.{s['kind']}.{side}", f"{I.TYPES[s['kind']][0]}, {s['category']} wave", "intel", I.PERSONA[s["category"]], s["hold"], side, p, [test], "A stage of a wave is followed by more of the same.", "Trends draw followers; stages say how far along that is.", forward=C.PAPER if days else None, since=since, genuine=days))
    return out


def _board(study: dict, page: dict) -> list[dict]:
    """The categories of the opportunity board with the whole plan each is followed by (trade/study.json)."""
    kinds, record = page.get("kinds", {}), {}
    for r in page.get("paper", {}).get("rows", []):
        if not r.get("older"):
            record[r["strategy"]] = r
    out = []
    for key, e in sorted(study.get("evidence", {}).items()):
        kind, side, h = key.split("|")
        a, b = e.get("early") or {}, e.get("late") or {}
        words = kinds.get(kind, {})
        entry, stop, exit_, _ = e["plan"].split(".")
        p = P.LEADER | {"version": e["strategy"], "universe": "US common stocks with a year of prices, $5M a day or more, companies now gone included", "direction": side, "signal": words.get("name", kind) + ", two engines or more agreeing", "entry": "next open, unless it opens more than 1.5 daily swings beyond the close" if entry == "now" else entry, "exit": f"{stop} stop, {exit_}, else the end of the holding time",
                        "hold": f"{h} sessions", "portfolio": "one idea a stock and category while it lasts", "execution": "stops filled during the day; the open when a price jumps over them"}
        s, t = a.get("opp_sure"), b.get("opp_sure")
        word = C.classify(a.get("by_opp"), b.get("by_opp"), s and s[1], t and t[1], s and s[2], t and t[2], e.get("chance")) if s and t else C.RESEARCHED
        test = P.T("Every opportunity of this category", p, word, "src/barstore/trade/study.json", periods="2017 to 2020 and 2021 to 2026; every year had been looked at before", n=(a.get("n") or 0) + (b.get("n") or 0), net=b.get("net"), ahead=b.get("ex"), low=t and t[1], high=t and t[2], early=a.get("by_opp"), late=b.get("by_opp"), worst=min((x for x in (a.get("worst"), b.get("worst")) if x is not None), default=None), chance=e.get("chance"),
                   mean_gain=b.get("gain"), mean_loss=b.get("loss"), won=b.get("won"), cost=b.get("cost"))
        r = record.get(e["strategy"], {})
        from barstore.alpha import plans as AP
        out.append(strategy(f"board.{kind}.{side}.{h}", f"{words.get('name', kind)}, {h} sessions", "board", AP.PERSONA[int(h)] if hasattr(AP, "PERSONA") and int(h) in AP.PERSONA else ("swing" if int(h) <= 10 else "momentum" if int(h) <= 21 else "position"), int(h), side, p, [test], words.get("why", ""), "Independent engines that agree should know more than one.", forward=C.PAPER if r else None, since=page.get("since") if r else None, genuine=int(r.get("evenings") or 0), exact=e["strategy"]))
    done = {r["key"] for r in out}
    for r in page.get("rows", []):                                              # categories the study did not run: the watchlist
        key = f"board.{r['kind']}.{r['side']}.{r['h']}"
        if key not in done:
            done.add(key)
            words, rule = kinds.get(r["kind"], {}), (r.get("order") or {}).get("words") or {}
            p = P.LEADER | {"version": r.get("strategy") or "not defined", "universe": "US common stocks with a year of prices, $5M a day or more", "direction": r["side"], "signal": words.get("name", r["kind"]), "entry": rule.get("entry_rule", "not defined"), "exit": f"{rule.get('stop_rule', 'no stop')}; {rule.get('exit_rule', 'the end of the holding time')}", "hold": f"{r['h']} sessions", "portfolio": "none: it is watched, not traded"}
            out.append(strategy(key, f"{words.get('name', r['kind'])}, {r['h']} sessions", "board", r["persona"], r["h"], r["side"], p, [], words.get("why", ""), "A wave may form; this alone is no reason to trade.", exact=r.get("strategy")))
    return out


def _lists(study: dict, page: dict) -> list[dict]:
    """The predicted lists: the best and worst 20 of a score, next open to the end of the holding time."""
    gain = {(r["score"], r["side"]): r for r in study.get("accounts", {}).get("runs", []) if r["run"] == "net"}
    out = []
    for l in page.get("lists", []):
        side, h, score = l["side"], l["h"], l["score"]
        p = P.LEADER | {"version": "models.json", "direction": side, "signal": f"{'best' if side == 'buy' else 'worst'} 20 of a day on: {page['words'].get(score, score)}", "exit": f"close of session {h}", "hold": f"{h} sessions", "portfolio": "20 a day"}
        tests = [P.T("The list, judged by order and by money", p, C.PROMISING if l["supported"] else C.INCONCLUSIVE, "src/barstore/quant/models.json", periods="2017 to 2020 and 2021 to 2026; every year had been looked at before", limits=["It did not both order stocks beyond luck and make money after costs in both periods."])]
        r = gain.get((f"{score} {h}", "buys"))
        if r and side == "buy":
            tests.append(P.T("An account buying the strongest names of this score", p | {"portfolio": "an account of up to 50 buys"}, C.classify(r["early"]["a_year"], r["late"]["a_year"], r["early"]["low"], r["late"]["low"], r["early"]["high"], r["late"]["high"]), "src/barstore/quant/study.json", a_year=[r["early"]["a_year"], r["late"]["a_year"]], worst_fall=min(r["early"]["worst_fall"], r["late"]["worst_fall"])))
        out.append(strategy(f"list.{score}.{h}.{side}", f"{page['words'].get(score, score)}, {h} sessions", "predicted", page["personas"].get(str(h), "quant"), h, side, p, tests, "The score puts tomorrow's stronger stocks first.", "Average of known factors, or weights learned on them.", forward=C.PAPER if page.get("evenings") else None, since=page.get("since"), genuine=page.get("evenings") or 0))
    return out


def _ideas(playbook, days: int, since: str | None) -> list[dict]:
    """Ideas by style (playbook.parquet). Their stops and targets were never tested as plans; some of their signals were."""
    out = []
    for (side, setup, bucket, kind), g in playbook.groupby(["side", "setup", "bucket", "kind"]):
        r, one = g.iloc[0], "buy" if side == "long" else "short"
        p = P.LEADER | {"version": "playbook 2", "universe": "US common stocks that pass the page's filters", "direction": one, "signal": f"{setup.replace('_', ' ')}, {r['horizon_label']}", "exit": f"{r['risk_atr']:g} daily ranges against it, {r['reward_atr']:g} for it, or the end of the holding time", "hold": r["horizon_label"], "sizing": "not defined", "portfolio": "not defined"}
        tests = [P.T("The signal alone: does it order stocks?", P.LEADER | {"version": "lab", "universe": P.LIVING, "direction": one, "signal": "single lab signals", "exit": "the end of the holding time", "hold": "its own", "costs": P.NONE}, C.RESEARCHED, "data/lab (13-year signal test)", limits=["A test of order among stocks, before costs, on companies that still trade. It is no test of this trade."])] if kind == "tested" else []
        out.append(strategy(f"ideas.{setup}.{bucket}.{one}", f"{setup.replace('_', ' ').capitalize()}, {r['horizon_label']}", "ideas", "swing" if r["bucket"] <= 4 else "position", r["horizon_label"], one, p, tests, "A chart pattern or signal is followed by a move worth several daily ranges.", "See the strategy library.", forward=C.SHADOW if days else None, since=since, genuine=days))
    return out


def _forming(results: dict) -> list[dict]:
    from barstore.intel import setups as I
    out = []
    for c, sides in results.get("ignition", {}).items():
        for w, e in sides.items():
            side = "buy" if w == "up" else "short"
            a, b = e["ex"]["learn"], e["ex"]["check"]
            p = C.plan(version="2026-12-31", universe=P.ALL, direction=side, signal=f"signs of a {c} wave forming near its level", entry="not defined", exit="not defined", hold=f"{I.HOLD[c]} sessions")
            test = P.T("The best tenth of the ignition score, bought or sold at the level", p | {"entry": "at the level", "exit": "the end of the holding time", "costs": P.COST}, C.classify(a["mean"], b["mean"], a["low"], b["low"], a["high"], b["high"]), "src/barstore/intel/results.json", ahead=b["mean"], low=b["low"], high=b["high"], order=e["order"]["mean"], limits=["It knows which stocks are likelier to break out. Buying them did not make more than the average stock."])
            out.append(strategy(f"forming.{c}.{side}", f"Forming now, {c} wave", "intel", I.PERSONA[c], I.HOLD[c], side, p, [test], "Quiet stocks gaining strength break out soon.", "Few sellers are left before a move.", history=C.DESCRIPTIVE))
    return out


def _mentions() -> list[dict]:
    return [strategy(f"mention.{k}", v, k, "all", None, "none", {}, [], "", "", history=C.DESCRIPTIVE) for k, v in P.MENTIONS.items()]


def build(data: Path) -> dict:
    """{"strategies": {key: line}, "counts": ...} from the files under `data` as they are tonight."""
    import pandas as pd
    data, opp = Path(data), Path(data, "opportunity")
    journal, page, lists = (_load(opp / f"{n}.json") for n in ("journal", "board", "quant"))
    days: dict[str, set] = {}
    for f, by in (("news_trades_log", lambda r: "News trade"), ("practice_plans_log", lambda r: {"dips": "Practice dip buys", "pairs": "Practice ETF pairs"}.get(r["track"]))):
        if (data / f"{f}.parquet").exists():
            for r in pd.read_parquet(data / f"{f}.parquet").to_dict("records"):
                days.setdefault(by(r), set()).add(r["as_of"])
    days = _written(journal, days)
    when = data / "book/recorded.parquet"
    if when.exists():
        from barstore.opportunity.journal import opens_at
        days["book.daily"] = {r.as_of for r in pd.read_parquet(when).itertuples() if r.recorded_at < opens_at(r.as_of)}
    from barstore.trade import commit as TC, shadow as SH
    line = [x["as_of"] for x in TC.log(opp / "board/paper/shadow") if not x.get("late")]
    days |= {k: set(line) for k in P.STRATEGIES if k.startswith("shadow.")}
    intel = _load(HERE / "intel/results.json")
    named = pd.read_parquet(opp / "opportunities.parquet", columns=["as_of"])["as_of"] if (opp / "opportunities.parquet").exists() else pd.Series(dtype=str)
    book = pd.read_parquet(data / "playbook.parquet") if (data / "playbook.parquet").exists() else None
    old = pd.read_parquet(data / "lead_journal.parquet", columns=["as_of"])["as_of"] if (data / "lead_journal.parquet").exists() else pd.Series(dtype=str)
    rows = [*_coded(days), *_rules(_load(HERE / "system/results.json"), _load(data / "strategy_signals.json"), days), *_setups(intel, int(named.nunique()), None if named.empty else str(named.min())), *_forming(intel), *_board(_load(HERE / "trade/study.json"), page),
            *(_lists(_load(HERE / "quant/study.json"), lists) if lists else []), *(_ideas(book, int(old.nunique()), None if old.empty else str(old.min())) if book is not None and len(book) else []), *_mentions()]
    out = {r["key"]: r for r in rows}
    if len(out) != len(rows):
        raise ValueError("two strategies have the same key")
    count = lambda f: {k: n for k in [*C.HISTORY, *C.FORWARD] if (n := sum(f(r) == k for r in rows))}
    return {"version": C.VERSION, "strategies": out, "history": count(lambda r: r["history"]), "forward": count(lambda r: r["forward"]["class"]), "validated": 0, "words": {k: {"name": a, "means": b} for k, (a, b) in C.CLASSES.items()}, "parts": list(C.PARTS)}
