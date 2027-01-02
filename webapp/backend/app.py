"""FastAPI app — thin routes over EngineService.

Run:
    BARSTORE_DATA_DIR=./data .venv/bin/uvicorn app:app --app-dir webapp/backend --reload
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import pathlib
import threading
from typing import Literal

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from schemas import BacktestRequest
from service import EngineService, BadRequest
from intraday_service import IntradayService
from movers_service import MoversService
from registry_service import RegistryService
from barstore.intraday.watchlist_store import WatchlistFull
from indicators_service import IndicatorsService
from scoring_service import ScoringService
from bucket_leads_service import BucketLeadsService
from lab_leads_service import LabLeadsService
from playbook_service import PlaybookService
from book_service import BookService
from barstore.lab.universes import UNIVERSES
from barstore import job_status
from barstore.schwab import snapshots
from reports_service import ReportsService
from research_service import ResearchService
from market_service import MarketService
from today_service import Today
from ideas_service import IdeasService


DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")


def with_trending_reasons(movers: dict, data_dir: str) -> dict:
    """The Trending page reads more of the news. Where it found the reason for the same session's move, News movers shows that one (`found`)."""
    try:
        with open(os.path.join(data_dir, "morning.json")) as f:
            t = json.load(f).get("trending") or {}
    except (OSError, ValueError):
        return movers
    if t.get("last_session") != movers.get("as_of"):
        return movers
    known = {r["ticker"]: r for r in t["rows"] if r["grade"] in ("solid", "explained", "industry") and "1D" in r["over"]}
    for m in movers["moves"]:
        r = known.get(m["ticker"])
        if r and m["reason"] in ("none", "other", None) and (r["side"] > 0) == (m["ret"] > 0):
            m["found"] = {"label": r["label"], "headline": r["headline"] if r["grade"] != "industry" else None}
    return movers


def create_app(data_dir: str | None = None, dist_dir: str | None = None) -> FastAPI:
    data_dir = data_dir or os.environ.get("BARSTORE_DATA_DIR", "./data")
    dist_dir = os.path.realpath(dist_dir or DIST)
    svc = EngineService(data_dir)
    intraday = IntradayService(data_dir)
    movers = MoversService(data_dir, intraday)
    indicators = IndicatorsService(data_dir)
    scoring = ScoringService(data_dir)
    bucket_leads = BucketLeadsService(data_dir)
    lab_leads = {name: LabLeadsService(data_dir, name) for name in UNIVERSES}
    playbook = PlaybookService(data_dir)
    book = BookService(data_dir)
    registry = RegistryService(data_dir)
    research_svc = ResearchService(data_dir)
    reports_svc = ReportsService(data_dir)
    market = MarketService(data_dir)
    ideas_svc = IdeasService(data_dir)
    live_today = Today(data_dir, etfs=market.all_etfs)
    app = FastAPI(title="Agentic Trading — Web App", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(BadRequest)
    async def _bad_request(_: Request, exc: BadRequest):
        return JSONResponse(status_code=422, content={"error": "bad_request", "detail": str(exc)})

    @app.exception_handler(Exception)
    async def _server_error(_: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"error": "engine_error", "detail": str(exc)})

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/meta")
    def meta():
        return svc.meta()

    @app.get("/api/dates")
    def dates():
        return svc.trading_dates()

    @app.get("/api/strategies")
    def strategies():
        return svc.strategies()

    @app.get("/api/criteria")
    def criteria():
        return svc.criteria_config()

    @app.get("/api/today")
    def today(as_of: str = Query(...), account_value: float = 100000.0):
        return svc.today(as_of=as_of, account_value=account_value)

    @app.get("/api/backtest/available")
    def backtest_available():
        return {"available": svc.backtest_available(), "max_tickers": svc.MAX_BACKTEST_TICKERS}

    @app.post("/api/backtest")
    def backtest(req: BacktestRequest):
        return svc.backtest(strategy=req.strategy, params=req.params, top_n=req.top_n,
                            start=req.start, end=req.end, account_value=req.account_value,
                            commission_bps=req.commission_bps)

    @app.get("/api/scorecard")
    def scorecard(strategy: str = Query(...), top_n: int = 3,
                  start: str = Query(...), end: str = Query(...),
                  account_value: float = 100000.0, commission_bps: float = 5.0):
        return svc.scorecard(strategy=strategy, params=None, top_n=top_n, start=start,
                             end=end, account_value=account_value, commission_bps=commission_bps)

    @app.post("/api/refresh")
    def refresh(as_of: str | None = None):
        return svc.precompute(as_of=as_of)

    @app.get("/api/sectors")
    def sectors():
        return svc.sectors_list()

    @app.get("/api/decisions")
    def decisions():
        """Model decision log — every threshold change with its evidence."""
        return bucket_leads.decisions()

    @app.get("/api/reference")
    def reference():
        """Map of where each kind of documentation lives."""
        return bucket_leads.reference()

    @app.get("/api/research/{ticker}")
    def research(ticker: str):
        """Per-ticker research report — assembled ON REQUEST only.

        Nothing here is precomputed or journaled: asking about a ticker must not turn
        it into a lead, or reports become a second unvalidated lead list.
        """
        return research_svc.report(ticker)

    @app.get("/api/reports")
    def reports_index():
        """Named reports this platform can run, so they can be asked for by name."""
        return {"reports": [
            {"name": "lead_cohort", "title": "Lead Cohort Report",
             "path": "/api/reports/cohort",
             "ask_for_it": "run the cohort report",
             "what": "The day's lead set as a cohort, segmented by market-cap band, "
                     "with signal quality, trade geometry and fundamentals side by "
                     "side, plus peer groups per setup.",
             "options": {
                 "setup": "narrow to one setup, e.g. momentum_continuation",
                 "bucket": "narrow to one horizon bucket",
                 "reference": "comma-separated non-lead tickers to compare against",
                 "setups_only": "false to include the composite buckets 5-7"}},
        ]}

    @app.get("/api/reports/cohort")
    def report_cohort(setup: str | None = None, bucket: int | None = None,
                      reference: str | None = None, setups_only: bool = True):
        """Lead Cohort Report — see reports_service for what it is built to show."""
        refs = [t for t in (reference or "").split(",") if t.strip()]
        return reports_svc.cohort(setup=setup, bucket=bucket,
                                  reference=refs, setups_only=setups_only)

    @app.get("/api/glossary")
    def glossary():
        """Buckets, setups, metrics and the lead pipeline, from the registry."""
        return bucket_leads.glossary()

    @app.get("/api/buckets")
    def bucket_list():
        """Horizon buckets and how many leads each produced last night."""
        return {"buckets": bucket_leads.buckets()}

    @app.get("/api/leads/buckets")
    def leads_by_bucket(bucket: int | None = None, sectors: str | None = None,
                        min_rr: float = 0.0, top_n: int = 50):
        """Nightly horizon-bucket leads, each a constructed trade (entry/stop/target)."""
        sector_list = [s for s in sectors.split(",") if s] if sectors else None
        return bucket_leads.leads(bucket=bucket, sectors=sector_list,
                                  min_rr=min_rr, top_n=top_n)

    @app.get("/api/playbook")
    def playbook_leads(side: Literal["long", "short"] = "long", bucket: int | None = None,
                       universe: Literal["all", "large"] = "all",
                       top_n: int = Query(50, ge=1, le=500)):
        """Every lead for one side, from every source, sorted by conviction."""
        return playbook.leads(side=side, bucket=bucket, universe=universe, top_n=top_n)

    @app.get("/api/playbook/buckets")
    def playbook_buckets(side: Literal["long", "short"] = "long",
                         universe: Literal["all", "large"] = "all"):
        return {"buckets": playbook.buckets(side, universe)}

    @app.get("/api/playbook/track")
    def playbook_track(since: str | None = None):
        """Ledger results by conviction tier and side (scored leads only)."""
        return playbook.track(since)

    @app.get("/api/watchlist/running")
    def running_watchlist():
        """Stocks already running, by theme: a watchlist, not a signal (scripts/precompute_watchlist.py)."""
        path = os.path.join(data_dir, "running.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/movers")
    def big_movers():
        """The last session's big moves with their news (scripts/precompute_movers.py)."""
        path = os.path.join(data_dir, "movers.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **with_trending_reasons(json.load(f), data_dir)}

    @app.get("/api/screens")
    def built_in_screens():
        """The built-in screens (scripts/precompute_screens.py)."""
        path = os.path.join(data_dir, "screens.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/themes")
    def market_themes():
        """Themes by year, what they did next, and where money is moving now (scripts/precompute_themes.py)."""
        path = os.path.join(data_dir, "themes.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/portfolio")
    def portfolio():
        """The RK indices: record, holdings and live returns (scripts/precompute_portfolio.py)."""
        path = os.path.join(data_dir, "portfolio.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/library")
    def strategy_library():
        """Known trading strategies and our own verdict on each."""
        from strategy_library import library
        return library()

    borrow_lock = threading.Lock()
    borrow_path = os.path.join(data_dir, "practice_borrow.json")

    def _borrow() -> dict:
        if not os.path.exists(borrow_path):
            return {}
        with open(borrow_path) as f:
            return json.load(f)

    @app.get("/api/practice")
    def practice_trades():
        """Practice trades on the one list (scripts/precompute_practice.py)."""
        from barstore import practice
        path = os.path.join(data_dir, "practice.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            d = json.load(f)
        return {"available": True, "updated": d["updated"], **practice.view(d["trades"], _borrow())}

    @app.get("/api/practice/plans")
    def practice_plans_view():
        """Practice trades on the dip buys and the ETF pairs (scripts/precompute_practice_plans.py)."""
        from barstore import practice_plans
        path = os.path.join(data_dir, "practice_plans.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            d = json.load(f)
        return {"available": True, "updated": d["updated"], "as_of": d["as_of"], "today": d.get("today"), **practice_plans.view(d["trades"])}

    lab_lock = threading.Lock()

    @app.post("/api/practice/borrow")
    def practice_borrow(as_of: str = Body(...), ticker: str = Body(...), can_short: bool | None = Body(None)):
        """The user's own note: could their broker short this name? null clears it."""
        with borrow_lock:
            notes = _borrow()
            key = f"{as_of}|{ticker}"
            if can_short is None:
                notes.pop(key, None)
            else:
                notes[key] = can_short
            with open(borrow_path + ".tmp", "w") as f:
                json.dump(notes, f)
            os.replace(borrow_path + ".tmp", borrow_path)
        return {"saved": True}

    @app.get("/api/focus")
    def focus_list():
        """The home page's one list and its record (scripts/precompute_focus.py)."""
        path = os.path.join(data_dir, "focus.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/data-health")
    def data_health():
        """The nightly data health check (scripts/check_health.py), or status unknown."""
        path = os.path.join(data_dir, "health", "latest.json")
        if not os.path.exists(path):
            return {"status": "unknown", "findings": []}
        with open(path) as f:
            return json.load(f)

    @app.get("/api/briefing")
    def premarket_briefing():
        """The pre-market briefing (scripts/precompute_briefing.py), or available=false."""
        path = os.path.join(data_dir, "briefing.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/morning")
    def morning():
        """The macro view, market news and pre-market movers (scripts/precompute_morning.py)."""
        path = os.path.join(data_dir, "morning.json")
        if not os.path.exists(path):
            return {"available": False}
        with open(path) as f:
            return {"available": True, **json.load(f)}

    @app.get("/api/today-moves")
    def today_moves(page: str = "macro"):
        """Today's live move for each row of a page that is built before the open."""
        return live_today.page(page)

    @app.get("/api/plan")
    def morning_plan():
        """The morning plan (scripts/precompute_plan.py) under one line each on the macro view, the industries and the themes."""
        def load(name):
            try:
                with open(os.path.join(data_dir, name)) as f:
                    return json.load(f)
            except (OSError, ValueError):
                return {}
        d = load("plan.json")
        if not d:
            return {"available": False}
        m, themes = load("morning.json"), load("themes.json").get("now") or []
        macro, ind = m.get("macro") or {}, [x for x in (m.get("industries") or {}).get("industries") or [] if x.get("rank") is not None]
        ind = sorted(ind, key=lambda x: -x["rank"])
        def short(x):
            return {"name": x["name"], "move": x["moves"].get("6M")}
        up = sorted((x for x in themes if x.get("above200") and x.get("m3") is not None), key=lambda x: -x["m3"])[:3]
        b, news = load("briefing.json"), m.get("news_trades") or {}
        events = [e for e in (b.get("economy") or {}).get("week", []) + (b.get("economy") or {}).get("today", []) if e.get("et_date") == d["trade_date"] and e.get("importance") in ("high", "medium")]
        return {"available": True, **d, "macro": {k: macro.get(k) for k in ("score", "label", "stance", "week_ago", "generated_at")} if macro else None,
                "industries": {"strong": [short(x) for x in ind[:3]], "weak": [short(x) for x in ind[::-1][:3]]},
                "themes": [{"name": x["theme"], "move": x["m3"]} for x in up], "news": news or None, "economy": sorted(events, key=lambda e: e["et_time"])}

    @app.get("/api/system")
    def trading_system():
        """The Trading system page (scripts/precompute_system.py) with the rulebook: who trades how, the signals and the strategies."""
        from barstore.system import rulebook
        try:
            with open(os.path.join(data_dir, "system.json")) as f:
                return {"available": True, **json.load(f), "rulebook": rulebook.payload()}
        except (OSError, ValueError):
            return {"available": False, "rulebook": rulebook.payload()}

    @app.get("/api/waves")
    def wave_map():
        """Every stock's waves in five lengths, and the industries and funds (scripts/precompute_waves.py)."""
        try:
            with open(os.path.join(data_dir, "waves.json")) as f:
                return {"available": True, **json.load(f)}
        except (OSError, ValueError):
            return {"available": False}

    @app.get("/api/strategy-signals")
    def strategy_signals(ticker: str | None = None):
        """Every strategy's rule, record and stocks of today (scripts/precompute_strategies.py). With a ticker: what each says about that stock now, and its past trades in it."""
        import pandas as pd

        from barstore.system import rulebook
        try:
            with open(os.path.join(data_dir, "strategy_signals.json")) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {"available": False}
        if ticker is None:
            return {"available": True, **d}
        grades = {(r["n"], r["side"]): r["grade"] for r in rulebook.payload()["results"]["traded"]}
        t, now, past = ticker.strip().upper(), {}, {}
        for r in d["rules"]:
            now.update({(r["n"], r["side"]): x for x in r["now"] if x["t"] == t})
        try:
            z = pd.read_parquet(os.path.join(data_dir, "strategy_trades.parquet"), filters=[("ticker", "==", t)])
        except (OSError, ValueError):
            z = pd.DataFrame()
        for k, g in z.groupby(["n", "side"]) if len(z) else ():
            c = g[g["counted"]]
            past[(int(k[0]), k[1])] = {"trades": len(c), "avg": round(float(c["r"].mean()) * 100, 2) if len(c) else None, "win": round(float((c["r"] > 0).mean()) * 100) if len(c) else None,
                                       "ex": round(float(c["ex"].mean()) * 100, 2) if len(c) else None, "list": [{"d": x.d, "entry": x.entry, "exit": x.exit, "state": x.state, "r": round(float(x.r) * 100, 1)} for x in g[g["state"].ne("new")].tail(12).iloc[::-1].itertuples()]}
        rows = [{"n": r["n"], "side": r["side"], "name": r["name"], "hold": r["hold"], "grade": grades.get((r["n"], r["side"]), "few"), "now": now.get((r["n"], r["side"])), "past": past.get((r["n"], r["side"]))} for r in d["rules"]]
        return {"available": True, "as_of": d["as_of"], "first": d["first"], "ticker": t, "known": bool(now or past), "stock": d["stocks"].get(t), "rows": [x for x in rows if x["now"] or x["past"]]}

    @app.get("/api/journal")
    def lead_journal():
        """The lead journal (scripts/precompute_journal.py) with what the price did after each rule's past signals."""
        from barstore.opportunity import store as opportunity
        try:
            with open(os.path.join(data_dir, "opportunity", "journal.json")) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {"available": False}
        return {"available": True, **d, "odds": opportunity.shipped("odds.json")}

    @app.get("/api/intel")
    def intelligence():
        """Phase 3 (scripts/precompute_intel.py): the evening's opportunities, and what the study found about setups, ranking and the chance of a breakout."""
        from barstore.intel import tonight
        try:
            with open(os.path.join(data_dir, "opportunity", "intel.json")) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {"available": False}
        r = tonight.shipped("results.json")
        r["setups"] = [{k: v for k, v in x.items() if k != "ranking"} for x in r.get("setups", [])]
        return {"available": True, **d, "study": r}

    def study(name: str) -> dict:
        from barstore.intel import tonight
        r = tonight.shipped(name)
        return {"available": bool(r), **r}

    @app.get("/api/lab/waves")
    def lab_waves():
        """Phase 4, wave research: six answers, detection, what followed each stage and catalyst, winners against others, similar cases, and the replay of past evenings."""
        from barstore.opportunity import features
        return {**study("research.json"), "features": {k: f"{v[0]}: {v[1][0].lower() + v[1][1:]}" for k, v in features.WHAT.items()}}

    @app.get("/api/lab/conditions")
    def lab_conditions():
        """Phase 4: every strategy and setup under 24 conditions, the ten hypotheses, what ranks an evening's setups, and strategies that repeat or contradict each other."""
        try:
            with open(os.path.join(data_dir, "strategy_signals.json")) as f:
                names = {f"{r['n']} {r['side']}": r["name"] for r in json.load(f)["rules"]}
        except (OSError, ValueError, KeyError):
            names = {}
        return {**study("matrix.json"), "names": names}

    @app.get("/api/lab/book")
    def lab_book():
        """Phase 4: the Daily Book as an account with costs, borrowing and order limits, in the past and from the first kept evening on."""
        try:
            with open(os.path.join(data_dir, "book", "account_live.json")) as f:
                live = json.load(f)
        except (OSError, ValueError):
            live = None
        return {**study("../book/account.json"), "live": live}

    @app.get("/api/predictions")
    def predictions():
        """Phase 5 (scripts/precompute_quant.py): the evening's best of each horizon and side, and the forward test so far."""
        try:
            with open(os.path.join(data_dir, "opportunity", "quant.json")) as f:
                return {"available": True, **json.load(f)}
        except (OSError, ValueError):
            return {"available": False}

    @app.get("/api/board")
    def opportunity_board():
        """Phases 6 and 7 (scripts/precompute_board.py): tonight's opportunities with their plans and readiness, the past of the very strategy each would be traded with, and the paper trades so far."""
        from barstore.trade import study
        try:
            with open(os.path.join(data_dir, "opportunity", "board.json")) as f:
                return {"available": True, "evidence": study.shipped()["evidence"], "use": {k: study.shipped()["plans"][v] for k, v in study.shipped()["use"].items()}, **json.load(f)}
        except (FileNotFoundError, KeyError):
            return {"available": False}

    @app.get("/api/lab/engines")
    def engine_lab():
        """What the four engines, their combinations, the categories of the board and the wave states were worth in the past."""
        from barstore.alpha import backlog, study
        return study.lab(backlog.BACKLOG)

    @app.get("/api/lab/trades")
    def trade_lab():
        """Phase 7: what entries, stops, exits and sizes made of the same past opportunities, the sixteen hypotheses, and the corrections of phase 6.1."""
        from barstore.trade import study
        return study.lab()

    @app.get("/api/lab/regimes")
    def regime_lab():
        """Phase 8: which market, group and stock conditions helped which strategy, what the learned wave lists were worth, and the sixteen ideas written down before the results."""
        from barstore.regime import suit
        x = suit.shipped()
        return {"available": bool(x), **x}

    @app.get("/api/lab/portfolio")
    def portfolio_lab():
        """Phase 9: momentum accounts, hedges and wave facts side by side, where the results came from, the thirteen hypotheses, and what the corrected wave outcomes changed."""
        f = pathlib.Path(__file__).resolve().parents[2] / "src/barstore/trade/portfolio_study.json"
        return {"available": True, **json.loads(f.read_text())} if f.exists() else {"available": False}

    @app.get("/api/lab/trades/groups")
    def trade_groups(h: int = Query(...), side: str = Query(...)):
        """The same by category and by market, sector, swings, trading and wave stage."""
        from barstore.trade import study
        x = study.cube(h, side)
        if x is None:
            raise HTTPException(404, "no such holding time or side")
        return x

    @app.get("/api/lab/factors")
    def lab_factors():
        """Phase 5: what fifteen factors, their families and two learned models knew and made, the early-wave lists next to plain rules, and the accounts."""
        return study("../quant/study.json")

    @app.get("/api/lab/opportunities")
    def lab_opportunities():
        """What the opportunity lab can do and the experiments run so far."""
        from barstore.intel import lab, market, setups
        folder = pathlib.Path(data_dir) / "opportunity" / "lab"
        return {"available": (folder / "medium.parquet").exists(), "kinds": {k: v[0] for k, v in setups.TYPES.items()}, "holds": setups.HOLD, "markets": list(market.STATES), "default": lab.DEFAULT, "runs": lab.latest(folder / "runs.jsonl")[:50]}

    @app.post("/api/lab/opportunities")
    def lab_run(spec: dict = Body(...), check: bool = Body(False)):
        """One experiment on past trades. `check` opens the years 2021 to 2026."""
        from barstore.intel import lab
        folder = pathlib.Path(data_dir) / "opportunity" / "lab"
        if not (folder / "medium.parquet").exists():
            raise HTTPException(404, "The past trades are not built yet")
        try:
            with lab_lock:
                return lab.run(folder, spec, check)
        except (ValueError, TypeError, AttributeError) as e:
            raise HTTPException(400, str(e))

    @app.get("/api/big-moves")
    def big_moves(year: int | None = None):
        """What came before big moves (scripts/run_mover_study.py), what the database holds, and the biggest moves of one year."""
        from barstore.opportunity import features, store as opportunity
        import pandas as pd
        root = os.path.join(data_dir, "opportunity")
        try:
            e = pd.read_parquet(os.path.join(root, "episodes.parquet"))
        except (OSError, ValueError):
            return {"available": False}
        years = sorted({int(y) for y in e["year"]}, reverse=True)
        y = year if year in years else years[0]
        rows = [{k: ((round(v, 4) if math.isfinite(v) else None) if isinstance(v, float) else v) for k, v in r.items()} for r in e[e["year"] == y].drop(columns="year").to_dict("records")]
        return {"available": True, "study": opportunity.shipped("movers.json"), "waves": opportunity.shipped("waves.json"), "database": opportunity.meta(root), "year": y, "years": years, "rows": rows,
                "what": {k: list(v) for k, v in features.WHAT.items()}, "living_only": list(features.LIVING_ONLY)}

    @app.get("/api/stock-day")
    def stock_day(ticker: str, day: str):
        """One stock on one evening: what was known, and what happened next."""
        import datetime as dt

        from barstore.opportunity import features, outcomes, store as opportunity
        try:
            day = dt.date.fromisoformat(day).isoformat()
        except ValueError:
            raise HTTPException(400, "The day must look like 2024-03-15")
        x = opportunity.one(os.path.join(data_dir, "opportunity"), ticker.strip().upper(), day)
        if x is None:
            return {"available": False}
        fit = lambda v: v if v is None or isinstance(v, str) else round(float(v), 5) if math.isfinite(v) else None
        f, o = ({k: fit(v) for k, v in x[p].items()} for p in ("features", "outcomes"))
        return {"available": True, "ticker": f["ticker"], "date": f["date"], "sector": f["sector"], "industry": f["industry"], "known": {k: f[k] for k in features.WHAT}, "what": {k: list(v) for k, v in features.WHAT.items()},
                "horizons": [{"h": h, **{k: o[f"{k}_{h}"] for k in ("ret", "mkt", "sec", "ind", "mfe", "mae", "vol", "path")}, "state": outcomes.STATES[int(o[f"state_{h}"])], "ok": int(o[f"state_{h}"]) in outcomes.USABLE} for h in outcomes.HORIZONS],
                "reached": {"up": {str(k): int(o[f"up_{k}"]) or None for k in outcomes.UP}, "down": {str(k): int(o[f"dn_{k}"]) or None for k in outcomes.DOWN}}, "seen": int(o["seen"]), "gap": o["entry_gap"]}

    @app.get("/api/registry")
    def registry_overview():
        """Every module's opportunities in one form: counts, twelve traders, shorts, waves, options (scripts/precompute_registry.py)."""
        return registry.overview()

    @app.get("/api/registry/stocks")
    def registry_stocks(kind: str | None = None, q: str | None = Query(None, max_length=40), top: int = Query(60, ge=1, le=1000)):
        """One line a stock: who names it, on which side, and why they differ."""
        return registry.stocks(kind, q, top)

    @app.get("/api/registry/evidence")
    def registry_evidence():
        """Every strategy by its exact plan, with its own tests, tests of other plans, and its forward record."""
        return registry.evidence()

    @app.get("/api/registry/stamps")
    def registry_stamps():
        return registry.stamps()

    @app.get("/api/registry/review")
    def registry_review():
        """What became of earlier leads, and the big moves nobody had."""
        return registry.review()

    @app.get("/api/registry/contribution")
    def registry_contribution():
        """Who carries the S&P 500 fund by size and who by strength."""
        return registry.contribution()

    @app.get("/api/registry/studies")
    def registry_studies():
        """Phase 10: does the board's order help, does contribution tell more than strength, what announces large moves."""
        return registry.studies()

    @app.get("/api/registry/opportunity/{opportunity:path}")
    def registry_opportunity(opportunity: str):
        return registry.opportunity(opportunity)

    @app.get("/api/freshness")
    def freshness(page: str | None = Query(None, max_length=40)):
        """Which session it is and which session every output is of."""
        return registry.freshness(page)

    @app.get("/api/jobs")
    def scheduled_jobs():
        """Whether every scheduled job did its latest run."""
        return job_status.report(data_dir)

    @app.get("/api/options/status")
    def options_status():
        """How the daily option-chain snapshot went, and recent sessions it missed."""
        return snapshots.report(data_dir)

    @app.get("/api/book")
    def daily_book(universe: Literal["all", "large"] = "all",
                   variant: Literal["industry_sector_neutral", "sector_neutral", "unconstrained"] = "industry_sector_neutral"):
        """The Daily Book on probation: today's 100/100 hedged book and its live record."""
        return book.book(universe=universe, variant=variant)

    @app.get("/api/lab/buckets")
    def lab_bucket_list(side: Literal["long", "short"] = "short",
                        universe: Literal["all", "large"] = "all"):
        """Horizon buckets with their live lab signals and lead counts for one side."""
        return {"buckets": lab_leads[universe].buckets(side)}

    @app.get("/api/leads/lab")
    def leads_from_lab(bucket: int | None = None,
                       side: Literal["long", "short"] = "short",
                       top_n: int = Query(50, ge=1, le=500),
                       universe: Literal["all", "large"] = "all"):
        """Nightly lab leads: built only from signals that passed the lab's bar —
        `universe=large` for stocks worth $2B+, from the large-cap lab's signals."""
        return lab_leads[universe].leads(bucket=bucket, side=side, top_n=top_n)

    @app.get("/api/leads")
    def leads(as_of: str | None = None, mcap_min: float | None = None,
              mcap_max: float | None = None, sectors: str | None = None,
              direction: str = "all", min_score: float = 0.0,
              min_price: float = 0.0, min_dollar_volume: float = 0.0,
              top_n: int = 25, min_confidence: float = 0.0):
        sector_list = [s for s in sectors.split(",") if s] if sectors else None
        filt = {"top_n": top_n, "min_confidence": min_confidence,
                "sectors": sector_list, "mcap_min": mcap_min, "mcap_max": mcap_max,
                "direction": direction}
        try:
            return scoring.screen(filt)
        except BadRequest:
            scoring.precompute()
            return scoring.screen(filt)

    @app.get("/api/scoring/config")
    def scoring_config():
        return scoring.config()

    @app.post("/api/scoring/precompute")
    def scoring_precompute():
        return {"count": scoring.precompute()}

    @app.post("/api/paper/record")
    def paper_record(as_of: str = Query(...), account_value: float = 100000.0):
        return svc.paper_record(as_of=as_of, account_value=account_value)

    @app.get("/api/paper/journal")
    def paper_journal():
        return svc.paper_journal()

    @app.get("/api/paper/livescorecard")
    def paper_livescorecard():
        return svc.paper_livescorecard()

    # ---- per-stock indicators (sub-project 11) --------------------------
    @app.get("/api/indicators/catalog")
    def indicators_catalog():
        return indicators.catalog()

    @app.get("/api/indicators/screen")
    def indicators_screen(flags: str | None = None, min_bullish: int = 0):
        # parse "rsi:bullish,ma_cross:bullish" -> {"rsi":"bullish", ...}
        filters = {}
        for pair in (flags or "").split(","):
            if ":" in pair:
                name, flag = pair.split(":", 1)
                if name.strip() and flag.strip():
                    filters[name.strip()] = flag.strip()
        try:
            return indicators.screen(filters, min_bullish=min_bullish)
        except BadRequest:
            # table not built yet — build it on demand, then screen
            indicators.precompute()
            return indicators.screen(filters, min_bullish=min_bullish)

    @app.post("/api/indicators/precompute")
    def indicators_precompute():
        return {"count": indicators.precompute()}

    @app.get("/api/indicators/{ticker}")
    def indicators_analyze(ticker: str):
        return indicators.analyze(ticker)

    # ---- market map: ETF returns + what drove SPY -------------------------
    @app.get("/api/market/day")
    def market_day(date: str | None = None):
        return market.day(date)

    @app.get("/api/market/live")
    def market_live(fund: str = "SPY"):
        """What is driving an index fund today, on Schwab's real-time quotes (read-only); the last close when there are none."""
        return market.live(fund)

    @app.get("/api/market/drivers")
    def market_drivers(fund: str = "SPY", period: str | None = "1M", start: str | None = None, end: str | None = None):
        """Every stock of an index fund over a period: days up, days down, return and points given to the fund."""
        return market.drivers(fund, period, start, end)

    @app.get("/api/market/window")
    def market_window(period: str | None = None, start: str | None = None, end: str | None = None, fund: str = "SPY"):
        """What drove an index fund over a named period (1D ... 1Y, YTD, LY) or between two dates."""
        return market.window(period, start, end, fund)

    @app.get("/api/market/trend")
    def market_trend(months: int = 6, fund: str = "SPY"):
        return market.trend(months, fund)

    @app.get("/api/market/etfs")
    def market_etfs(period: str = "10D", start: str | None = None, end: str | None = None):
        """ETF returns: single days for short windows, a summary for all."""
        return market.etfs(period, start, end)

    # ---- idea book: the user's own trade ideas ------------------------------
    @app.get("/api/ideas/buckets")
    def ideas_buckets():
        return ideas_svc.buckets()

    @app.post("/api/ideas/buckets")
    async def ideas_add_bucket(req: Request):
        body = await req.json()
        return ideas_svc.add_bucket(body.get("name", ""))

    @app.get("/api/ideas/scorecard")
    def ideas_scorecard(first_only: bool = False, direction: str | None = None):
        return ideas_svc.scorecard(first_only=first_only, direction=direction)

    @app.get("/api/ideas")
    def ideas_list(bucket: str | None = None, direction: str | None = None,
                   limit: int | None = None):
        return ideas_svc.list_ideas(bucket=bucket, direction=direction, limit=limit)

    @app.post("/api/ideas")
    async def ideas_add(req: Request):
        body = await req.json()
        return ideas_svc.add_idea(body.get("ticker", ""), body.get("direction", ""),
                                  body.get("bucket", ""), note=body.get("note", ""))

    @app.delete("/api/ideas/{idea_id}")
    def ideas_delete(idea_id: int):
        ideas_svc.delete_idea(idea_id)
        return {"deleted": idea_id}

    # ---- real-time intraday leads (sub-project 10) ----------------------
    @app.post("/api/intraday/start")
    async def intraday_start(req: Request):
        body = await req.json() if await req.body() else {}
        return await intraday.start(source=body.get("source", "replay"),
                                    watchlist=body.get("watchlist"))

    @app.post("/api/intraday/stop")
    async def intraday_stop():
        return await intraday.stop()

    @app.get("/api/intraday/status")
    def intraday_status():
        return intraday.status()

    @app.get("/api/intraday/watchlist")
    def intraday_watchlist_get():
        return {"watchlist": intraday.watchlist, "saved_watchlist": intraday.saved.items(),
                "watchlist_cap": intraday.saved.cap}

    @app.post("/api/intraday/watchlist")
    async def intraday_watchlist_set(req: Request):
        body = await req.json() if await req.body() else {}
        try:
            return intraday.set_watchlist(add=body.get("add", []), remove=body.get("remove", []),
                                          group=body.get("group") or "stocks")
        except WatchlistFull as e:
            raise BadRequest(str(e))

    @app.get("/api/live/movers")
    def live_movers(top: int = Query(10, ge=1, le=50)):
        return movers.movers(top=top)

    @app.get("/api/intraday/netbuy")
    def intraday_netbuy(points: int = Query(78, ge=2, le=390)):
        return intraday.net_buying(max_points=points)

    @app.get("/api/intraday/leads")
    def intraday_leads():
        return intraday.todays_leads()

    @app.post("/api/intraday/purge")
    def intraday_purge():
        return intraday.purge_today()

    @app.get("/api/intraday/stream")
    async def intraday_stream():
        q = intraday.subscribe()

        async def event_gen():
            try:
                while True:
                    evt = await q.get()
                    yield f"data: {json.dumps(evt)}\n\n"
            except asyncio.CancelledError:
                pass
            finally:
                intraday.unsubscribe(q)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    # The built frontend (npm run build), when present: files as-is, any other non-API path
    # gets index.html so client-side routes (/live, /horizons, ...) load directly.
    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        index = os.path.join(dist_dir, "index.html")
        if path == "api" or path.startswith("api/") or not os.path.exists(index):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        f = os.path.realpath(os.path.join(dist_dir, path))
        if path and f.startswith(dist_dir + os.sep) and os.path.isfile(f):
            return FileResponse(f)
        return FileResponse(index)

    return app


app = create_app()
