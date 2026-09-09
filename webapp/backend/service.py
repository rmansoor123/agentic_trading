"""Backend service layer — a thin, JSON-friendly adapter over the engine.

Holds no business logic of its own: it constructs engine objects (BarStore, Ranker,
RiskManagedConstructor, ReportBuilder, BacktestEngine, Scorecard, paper modules),
calls them, and returns plain JSON-serializable structures. Invalid input raises
BadRequest, which the FastAPI layer maps to HTTP 422.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from barstore.store.barstore import BarStore
from barstore import sessions
from barstore.strategy.runner import StrategyRunner, signal_window_start
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.strategy.baselines.mean_reversion import MeanReversion
from barstore.strategy.baselines.momentum import Momentum
from barstore.ranking.ranker import Ranker
from barstore.ranking.combiner import WeightedEnsemble
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor
from barstore.report.builder import ReportBuilder
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.eval.scorecard import Scorecard
from barstore.paper.journal import PaperJournal
from barstore.paper.outcome import OutcomeEvaluator
from barstore.paper.livescorecard import LiveScorecard
from barstore.report.rationale import build_rationale
from barstore.config import load_config
from enrich import technicals

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")


class BadRequest(Exception):
    """Invalid client input (unknown strategy, out-of-range date, bad params)."""


# name -> (label, description, default params, class)
STRATEGY_CATALOG = {
    "ma_crossover": {
        "label": "MA Crossover",
        "description": "Fast moving average vs slow. BUY when fast > slow, SELL when fast < slow.",
        "params": {"fast": 10, "slow": 30, "k": 10.0},
        "cls": MACrossover,
    },
    "mean_reversion": {
        "label": "Mean Reversion",
        "description": "Z-score of latest close vs its lookback window. BUY oversold, SELL overbought.",
        "params": {"lookback": 20, "entry_z": 2.0, "k": 25.0},
        "cls": MeanReversion,
    },
    "momentum": {
        "label": "Momentum",
        "description": "Cross-sectional relative strength: 12-1 momentum (12-month return "
                       "skipping the most recent month) ranked across the universe.",
        "params": {"lookback": 252, "skip": 21, "top_pct": 0.2, "bottom_pct": 0.2},
        "cls": Momentum,
    },
}


def _jsonable(obj):
    """Recursively coerce numpy/pandas scalars to native Python for JSON."""
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, float) and (np.isnan(obj) or np.isinf(obj)):
        return None
    return obj


def _rescale_dollars(report: dict, account_value: float) -> dict:
    """A cached report is stored at a reference account size; suggested_dollars scale
    linearly with account_value, so rescale on read to serve any account size."""
    out = dict(report)
    recs = []
    for rec in report.get("recommendations", []):
        rec = dict(rec)
        rec["suggested_dollars"] = float(rec.get("suggested_weight", 0.0)) * account_value
        recs.append(rec)
    out["recommendations"] = recs
    return out


def _make_strategy(name: str, params: dict | None):
    if name not in STRATEGY_CATALOG:
        raise BadRequest(f"unknown strategy '{name}'. choices: {sorted(STRATEGY_CATALOG)}")
    merged = dict(STRATEGY_CATALOG[name]["params"])
    if params:
        unknown = set(params) - set(merged)
        if unknown:
            raise BadRequest(f"unknown params for {name}: {sorted(unknown)}")
        merged.update(params)
    try:
        return STRATEGY_CATALOG[name]["cls"](**merged)
    except TypeError as e:
        raise BadRequest(str(e))


class EngineService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.journal_path = os.path.join(data_dir, "paper_journal.parquet")
        try:
            self.criteria = load_config(_CONFIG_PATH).criteria or {}
        except Exception:                            # noqa: BLE001 — fall back to code defaults
            self.criteria = {}

    # ---- metadata --------------------------------------------------------
    def meta(self) -> dict:
        return _jsonable(self.store.store_meta())

    def trading_dates(self) -> list[str]:
        """Dates with enough history for every strategy to be active (momentum
        needs ~126 bars). Drives the Today date-picker."""
        bars = self.store._read_table("bars")
        # Sessions only — the date-picker must not offer a market holiday. The vendor
        # prints a few dozen rows on closed days and they would appear as selectable.
        cov = sessions.session_coverage(bars)
        all_dates = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
        warmup = STRATEGY_CATALOG["momentum"]["params"]["lookback"] + 5
        return all_dates[warmup:] if len(all_dates) > warmup else all_dates

    def _check_date(self, as_of: str) -> None:
        dates = self.trading_dates()
        if not dates or as_of < dates[0] or as_of > dates[-1]:
            raise BadRequest(
                f"as_of '{as_of}' outside store range {dates[0] if dates else '?'}"
                f"..{dates[-1] if dates else '?'}")

    def strategies(self) -> list[dict]:
        return [{"name": name, "label": meta["label"], "description": meta["description"],
                 "params": meta["params"]} for name, meta in STRATEGY_CATALOG.items()]

    def criteria_config(self) -> dict:
        """The tunable criteria in effect (config.yaml `criteria:` block), read-only."""
        return _jsonable(self.criteria)

    # ---- today (ensemble of all three baselines) -------------------------
    # tradeability filters (config REQ-3.3 / DATA-1.8): keeps the daily report to
    # liquid, tradeable names instead of ranking thousands of illiquid tickers.
    MIN_PRICE = 5.0
    MIN_DOLLAR_VOLUME = 1_000_000

    def _ensemble_builder(self, account_value: float) -> ReportBuilder:
        # all tunables sourced from config.yaml `criteria:` (single source of truth),
        # falling back to each strategy's own defaults when a key is absent.
        c = self.criteria
        strategies = [
            MACrossover(**c.get("ma", {})),
            MeanReversion(**c.get("mean_reversion", {})),
            Momentum(**c.get("momentum", {})),
        ]
        weights = c.get("weights") or {n: 1.0 for n in STRATEGY_CATALOG}
        filt = c.get("filters", {})
        runner = StrategyRunner(self.store, lookback=252,
                                min_price=filt.get("min_price", self.MIN_PRICE),
                                min_dollar_volume=filt.get("min_dollar_volume", self.MIN_DOLLAR_VOLUME))
        ranker = Ranker(runner, strategies, WeightedEnsemble(), weights)
        risk = RiskManagedConstructor(self.store, FixedFractional(),
                                      max_position=0.34, max_total=1.0)
        return ReportBuilder(self.store, ranker, risk, account_value=account_value,
                             stop_pct=c.get("stop_pct", 0.08),
                             target_r=c.get("target_r", 2.0),
                             risk_per_trade=c.get("risk_per_trade", 0.01))

    def today(self, as_of: str, account_value: float = 100000.0,
              current_holdings=None, use_cache: bool = True) -> dict:
        """Serve the daily report. Reads the precomputed cache when present (instant);
        computes live only as a fallback. Dollar figures rescale to any account_value."""
        self._check_date(as_of)
        if use_cache and not current_holdings:
            cached = self._load_cached_report(as_of)
            if cached is not None:
                return _rescale_dollars(cached, account_value)
        return self._compute_today(as_of, account_value, current_holdings)

    def _compute_today(self, as_of: str, account_value: float, current_holdings=None) -> dict:
        report = self._ensemble_builder(account_value).build(
            as_of=as_of, current_holdings=current_holdings or [])
        out = report.to_dict()
        # enrich each rec: fundamentals + technicals + rationale (batch/precompute cost)
        for rec in out["recommendations"]:
            t = rec["ticker"]
            meta = self.store.metadata(t)
            rec["name"] = meta.get("name", t)
            rec["sector"] = meta.get("sector", "")
            rec["industry"] = meta.get("industry", "")
            rec["market_cap"] = float(meta.get("market_cap", 0.0) or 0.0)
            rec["shares_outstanding"] = float(meta.get("shares_outstanding", 0.0) or 0.0)
            rec["dollar_volume"] = self.store.dollar_volume(t, as_of)
            hist = self.store.history(t, signal_window_start(as_of), as_of, as_of)
            rec.update(technicals(hist))
            rec["rationale"] = build_rationale(rec.get("rules", {}),
                                               rec.get("contributions", {}), rec["direction"])
        return _jsonable(out)

    # ---- precompute / cache (compute once, serve many) -------------------
    def _cache_dir(self) -> str:
        return os.path.join(self.data_dir, "cache")

    def _report_cache_path(self, as_of: str) -> str:
        return os.path.join(self._cache_dir(), f"daily_report_{as_of}.json")

    def _load_cached_report(self, as_of: str) -> dict | None:
        path = self._report_cache_path(as_of)
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f)

    def precompute(self, as_of: str | None = None,
                   account_value: float = 100000.0) -> dict:
        """Compute the daily report once (the ~minutes batch step) and cache it."""
        if as_of is None:
            dates = self.trading_dates()
            if not dates:
                raise BadRequest("no trading dates in store")
            as_of = dates[-1]
        self._check_date(as_of)
        report = self._compute_today(as_of, account_value)
        report["computed_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        report["cache_ref_account"] = account_value
        os.makedirs(self._cache_dir(), exist_ok=True)
        with open(self._report_cache_path(as_of), "w") as f:
            json.dump(report, f)
        with open(os.path.join(self._cache_dir(), "latest.json"), "w") as f:
            json.dump({"as_of": as_of, "computed_at": report["computed_at"]}, f)
        return {"as_of": as_of, "computed_at": report["computed_at"],
                "recommendations": len(report["recommendations"])}

    # ---- screening (filter the cached enriched report on read) -----------
    def sectors_list(self) -> list[str]:
        secs = self.store._read_table("securities")
        return sorted({s for s in secs["sector"].dropna().tolist() if s})

    def screen_leads(self, as_of: str | None = None, *, mcap_min: float | None = None,
                     mcap_max: float | None = None, sectors=None, direction: str = "all",
                     min_score: float = 0.0, min_price: float = 0.0,
                     min_dollar_volume: float = 0.0, top_n: int = 0) -> dict:
        if as_of is None:
            dates = self.trading_dates()
            if not dates:
                raise BadRequest("no trading dates in store")
            as_of = dates[-1]
        self._check_date(as_of)
        cached = self._load_cached_report(as_of)
        report = cached if cached is not None else self._compute_today(as_of, 100000.0)

        n_strat = max(1, len(STRATEGY_CATALOG))
        sectors_set = set(sectors) if sectors else None
        dir_want = direction.upper() if direction and direction.lower() != "all" else None
        mcap_active = mcap_min is not None or mcap_max is not None

        out = []
        for rec in report.get("recommendations", []):
            score100 = min(100.0, abs(float(rec.get("score", 0.0))) / n_strat)
            mc = float(rec.get("market_cap", 0.0) or 0.0)
            if mcap_active and mc <= 0.0:            # null market cap excluded when filtering by it
                continue
            if mcap_min is not None and mc < mcap_min:
                continue
            if mcap_max is not None and mc > mcap_max:
                continue
            if sectors_set is not None and rec.get("sector", "") not in sectors_set:
                continue
            if dir_want and rec.get("direction") != dir_want:
                continue
            if score100 < min_score:
                continue
            if float(rec.get("current_price", 0.0)) < min_price:
                continue
            if float(rec.get("dollar_volume", 0.0)) < min_dollar_volume:
                continue
            out.append({**rec, "score_100": round(score100, 1)})

        # rank by conviction; a "lead" is the top-N slice, not the whole universe.
        out.sort(key=lambda r: -r["score_100"])
        total_matches = len(out)
        if top_n and top_n > 0:
            if dir_want is None:
                # top-N BUYs and top-N SELLs by conviction (HOLDs are context, not leads)
                buys = [r for r in out if r.get("direction") == "BUY"][:top_n]
                sells = [r for r in out if r.get("direction") == "SELL"][:top_n]
                out = sorted(buys + sells, key=lambda r: -r["score_100"])
            else:
                out = out[:top_n]

        return _jsonable({"as_of": as_of, "match_count": len(out),
                          "total_matches": total_matches, "leads": out})

    # ---- backtest / scorecard -------------------------------------------
    # Backtesting is O(days x tickers x adjust) and not yet vectorized — it would hang
    # for hours on the full real universe. Gate it until the backtest performance pass.
    MAX_BACKTEST_TICKERS = 200

    def backtest_available(self) -> bool:
        return int(self.store._read_table("bars")["ticker"].nunique()) <= self.MAX_BACKTEST_TICKERS

    def _run_backtest(self, strategy: str, params: dict | None, top_n: int,
                      start: str, end: str, account_value: float,
                      commission_bps: float):
        n_tickers = int(self.store._read_table("bars")["ticker"].nunique())
        if n_tickers > self.MAX_BACKTEST_TICKERS:
            raise BadRequest(
                f"Backtesting is disabled on the full dataset ({n_tickers:,} tickers) — "
                "the backtester isn't vectorized yet and would take hours. This is a "
                "planned performance pass (see ROADMAP 'edge track').")
        if top_n < 1:
            raise BadRequest("top_n must be >= 1")
        if start >= end:
            raise BadRequest("start must be before end")
        self._check_date(start)
        self._check_date(end)
        strat = _make_strategy(strategy, params)
        engine = BacktestEngine(StrategyRunner(self.store, lookback=252),
                                initial_cash=account_value)
        cost = CostModel(commission_bps=commission_bps, slippage_bps=0.0)
        result = engine.run(strat, EqualWeightTopN(top_n), cost, start, end)
        bench = self.store.benchmark(start, end, as_of=end)
        scorecard = Scorecard.from_result(result, bench)
        return result, scorecard, bench

    def backtest(self, strategy: str, params: dict | None, top_n: int,
                 start: str, end: str, account_value: float,
                 commission_bps: float = 5.0) -> dict:
        result, sc, bench = self._run_backtest(
            strategy, params, top_n, start, end, account_value, commission_bps)

        ec = result.equity_curve
        equity_curve = [{"date": r["date"], "equity": float(r["equity"])}
                        for _, r in ec.iterrows()]
        drawdown_curve = [{"date": r["date"], "drawdown": float(r["drawdown"])}
                          for _, r in sc.drawdown_series.iterrows()]

        # rebase benchmark to the same starting capital for an apples-to-apples overlay
        b = bench.sort_values("date")
        benchmark_curve = []
        if not b.empty:
            base = float(b.iloc[0]["close"])
            bmap = {row["date"]: float(row["close"]) for _, row in b.iterrows()}
            last = base
            for pt in equity_curve:
                last = bmap.get(pt["date"], last)
                benchmark_curve.append({"date": pt["date"],
                                        "equity": account_value * (last / base)})

        return _jsonable({
            "strategy": strategy,
            "equity_curve": equity_curve,
            "drawdown_curve": drawdown_curve,
            "benchmark_curve": benchmark_curve,
            "scorecard": self._scorecard_dict(sc),
            "costs": {"total_costs": result.total_costs, "num_trades": result.num_trades},
            "trades": [{"date": r["date"], "ticker": r["ticker"], "side": r["side"],
                        "shares": int(r["shares"]), "price": float(r["price"]),
                        "commission": float(r["commission"])}
                       for _, r in result.trade_log.head(200).iterrows()],
        })

    @staticmethod
    def _scorecard_dict(sc: Scorecard) -> dict:
        d = asdict(sc)
        d.pop("equity_series", None)
        d.pop("drawdown_series", None)
        return d

    def scorecard(self, strategy: str, params: dict | None, top_n: int,
                  start: str, end: str, account_value: float = 100000.0,
                  commission_bps: float = 5.0) -> dict:
        _, sc, _ = self._run_backtest(
            strategy, params, top_n, start, end, account_value, commission_bps)
        return _jsonable(self._scorecard_dict(sc))

    # ---- paper trade -----------------------------------------------------
    def paper_record(self, as_of: str, account_value: float = 100000.0) -> dict:
        self._check_date(as_of)
        report = self._ensemble_builder(account_value).build(as_of=as_of)
        PaperJournal(self.journal_path).record(report)
        return {"recorded": as_of, "rows": int(len(PaperJournal(self.journal_path).load()))}

    def paper_journal(self) -> list[dict]:
        df = PaperJournal(self.journal_path).load()
        return _jsonable(df.to_dict(orient="records"))

    def paper_livescorecard(self, horizon: int = 5) -> dict:
        journal = PaperJournal(self.journal_path).load()
        outcomes = OutcomeEvaluator(self.store, horizon=horizon).evaluate(journal)
        # reference backtest gives the expected (backtest) win-rate for divergence
        ref = None
        dates = self.trading_dates()
        if dates:
            try:
                _, ref, _ = self._run_backtest(
                    "ma_crossover", None, 3, dates[0], dates[-1], 100000.0, 5.0)
            except BadRequest:
                ref = None
        live = LiveScorecard.from_outcomes(outcomes, backtest_scorecard=ref)
        return _jsonable({**asdict(live),
                          "outcomes": outcomes.to_dict(orient="records")})
