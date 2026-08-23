"""ScoringService — build the universe factor matrix, compute the composite lead
score + confidence, rank top-N BUY / bottom-N SELL, cache, and screen."""
from __future__ import annotations

import json
import os

import pandas as pd

from barstore.config import load_config
from barstore.store.barstore import BarStore
from barstore.indicators import technical as ti
from barstore.indicators import flags as ind_flags
from barstore.scoring import factors as scf
from barstore.scoring.composite import score_universe, FACTOR_SPEC
from indicators_service import IndicatorsService
from service import BadRequest

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")
# panel factors that come straight from indicators.flags.analyze values
# key = FACTOR_SPEC name, value = panel indicator name
_PANEL = {"ma_cross": "ma_cross", "macd": "macd", "adx_dir": "adx", "rsi": "rsi",
          "stochastic": "stochastic", "bollinger_pctb": "bollinger_pctb",
          "pct_52w": "pct_52w", "obv_slope": "obv_slope", "rs_spy": "rs_spy",
          "rs_sector": "rs_sector", "pe": "pe", "peg": "peg", "pb": "pb", "ps": "ps",
          "ev_ebitda": "ev_ebitda", "roe": "roe", "profit_margin": "profit_margin",
          "eps_growth": "eps_growth", "dividend_yield": "dividend_yield",
          "analyst_upside": "analyst"}


class ScoringService:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.ind = IndicatorsService(data_dir)          # reuse history/universe plumbing
        self.table_path = os.path.join(data_dir, "scored_leads.parquet")
        try:
            self.cfg = load_config(_CONFIG_PATH).scoring or {}
        except Exception:                                # noqa: BLE001
            self.cfg = {}

    def config(self) -> dict:
        return self.cfg

    def _report_recs(self, as_of: str) -> dict[str, dict]:
        """Full rec dict per ticker from the cached daily report."""
        rep = os.path.join(self.data_dir, "cache", f"daily_report_{as_of}.json")
        if not os.path.exists(rep):
            return {}
        with open(rep) as f:
            recs = json.load(f).get("recommendations", [])
        return {r["ticker"]: r for r in recs if "ticker" in r}

    def _ensemble_scores(self, as_of: str) -> dict[str, float]:
        """Legacy 3-strategy net score per ticker from the cached daily report."""
        return {t: float(r.get("score", 0.0)) for t, r in self._report_recs(as_of).items()}

    def _build_matrix(self, as_of: str, start: str) -> tuple[dict, dict]:
        secs = self.store._read_table("securities")
        rows = {r["ticker"]: dict(r) for _, r in secs.iterrows()}
        tickers = self.store.universe(as_of, min_price=self.ind.MIN_PRICE,
                                      min_dollar_volume=self.ind.MIN_DOLLAR_VOLUME)
        bench = self.ind._bench_return(start, as_of)
        sector_ret = self.ind._sector_returns(secs, tickers, start, as_of)
        ens = self._ensemble_scores(as_of)
        f = self.cfg.get("factors", {})
        horizons = f.get("momentum", {}).get("horizons", [21, 63, 126])
        rp = f.get("rs_percentile", {})
        vv = f.get("vol_vs_avg", {})
        mas = tuple(f.get("trend_template", {}).get("ma", [50, 150, 200]))

        matrix, meta = {}, {}
        for t in tickers:
            hist = self.store.history(t, start, as_of, as_of)
            if hist.empty:
                continue
            closes = pd.Series(hist["close"], dtype="float64")
            vols = pd.Series(hist["volume"], dtype="float64")
            row = rows.get(t, {})
            sec = row.get("sector") or ""
            ctx = ind_flags.IndicatorContext(
                hist[["open", "high", "low", "close", "volume"]].reset_index(drop=True),
                row, bench, sector_ret.get(sec))
            panel = {i["name"]: i["value"]
                     for i in ind_flags.analyze(ctx, self.ind.thresholds)["indicators"]}
            fac = {name: panel.get(src) for name, src in _PANEL.items()}
            fac["trend_template"] = scf.trend_template(closes, mas=mas)
            fac["mom_1m"] = ti.momentum(closes, window=horizons[0])
            fac["mom_3m"] = ti.momentum(closes, window=horizons[1])
            fac["mom_6m"] = ti.momentum(closes, window=horizons[2])
            fac["rs_percentile"] = scf.mom_12_1(
                closes, window=rp.get("window", 252), skip=rp.get("skip", 21))
            fac["vol_vs_avg"] = scf.vol_vs_avg(
                vols, short=vv.get("short", 20), long=vv.get("long", 50))
            fac["ensemble_signal"] = ens.get(t)
            matrix[t] = fac
            meta[t] = {"ticker": t, "name": row.get("name", t), "sector": sec,
                       "industry": row.get("industry", ""),
                       "market_cap": float(row.get("market_cap", 0.0) or 0.0),
                       "current_price": float(closes.iloc[-1]),
                       "dollar_volume": self.store.dollar_volume(t, as_of)}
        return matrix, meta

    def score(self, as_of: str | None = None) -> dict:
        dates = self.ind._dates()
        if not dates:
            raise BadRequest("store has no bars")
        as_of = as_of or dates[-1]
        start = self.ind._start(dates)
        matrix, meta = self._build_matrix(as_of, start)
        scored = score_universe(matrix, self.cfg.get("category_weights", {}),
                                self.cfg.get("confidence", {}))
        return {"as_of": as_of, "scored": scored, "meta": meta}

    # Fields to pull from the daily report rec (default None when ticker absent)
    _REC_FIELDS = (
        "stop", "target", "suggested_shares", "suggested_dollars",
        "suggested_weight", "risk_per_share", "recent_return",
        "week52_high", "week52_low", "week52_pos", "volatility_20d",
        "shares_outstanding", "rationale",
    )
    # Columns stored as JSON strings in parquet to avoid numpy object issues on read
    _JSON_COLS = ("category_scores", "top_contributors", "rationale")

    def precompute(self) -> int:
        res = self.score()
        report_recs = self._report_recs(res["as_of"])
        rows = []
        for t, s in res["scored"].items():
            m = res["meta"][t]
            top = sorted(s["contributions"].items(), key=lambda kv: -abs(kv[1]))[:6]
            rec = report_recs.get(t, {})
            enriched = {field: rec.get(field) for field in self._REC_FIELDS}
            category_scores = {k: round(v, 3) for k, v in s["category_scores"].items()}
            top_contributors = [{"factor": k, "value": round(v, 3)} for k, v in top]
            rows.append({**m, **enriched, "as_of": res["as_of"],
                         "composite_score": round(s["composite"], 4),
                         "confidence": round(s["confidence"], 1),
                         "direction": s["direction"],
                         "agreement": round(s["agreement"], 3),
                         "category_scores": json.dumps(category_scores),
                         "top_contributors": json.dumps(top_contributors),
                         "rationale": json.dumps(enriched.get("rationale"))})
        df = pd.DataFrame(rows)
        df.to_parquet(self.table_path, index=False)
        return len(rows)

    def _read_table(self) -> pd.DataFrame:
        if not os.path.exists(self.table_path):
            raise BadRequest("scored leads not built yet; run precompute()")
        df = pd.read_parquet(self.table_path)
        # Deserialize JSON-encoded columns back to native Python objects
        for col in self._JSON_COLS:
            if col in df.columns:
                df[col] = df[col].apply(lambda v: json.loads(v) if isinstance(v, str) else v)
        return df

    @staticmethod
    def _sanitize(lead: dict) -> dict:
        """Replace NaN/inf floats with None so the dict is JSON-safe."""
        import math
        return {
            k: (None if isinstance(v, float) and not math.isfinite(v) else v)
            for k, v in lead.items()
        }

    def screen(self, filters: dict) -> dict:
        df = self._read_table()
        top_n = int(filters.get("top_n", self.cfg.get("top_n", 25)))
        min_conf = float(filters.get("min_confidence", self.cfg.get("min_confidence", 0)))
        sectors = filters.get("sectors")
        mcap_min, mcap_max = filters.get("mcap_min"), filters.get("mcap_max")
        rows = df[df["confidence"] >= min_conf]
        if sectors:
            rows = rows[rows["sector"].isin(sectors)]
        if mcap_min is not None:
            rows = rows[(rows["market_cap"] > 0) & (rows["market_cap"] >= mcap_min)]
        if mcap_max is not None:
            rows = rows[(rows["market_cap"] > 0) & (rows["market_cap"] <= mcap_max)]
        direction = str(filters.get("direction", "all")).lower()
        buys = rows[rows["direction"] == "BUY"].sort_values("composite_score", ascending=False).head(top_n)
        sells = rows[rows["direction"] == "SELL"].sort_values("composite_score").head(top_n)
        if direction == "buy":
            leads = buys.to_dict("records")
        elif direction == "sell":
            leads = sells.to_dict("records")
        else:
            leads = pd.concat([buys, sells]).to_dict("records")
        leads = [self._sanitize(L) for L in leads]
        return {"as_of": df["as_of"].iloc[0] if len(df) else None,
                "total_matches": int(len(rows)), "match_count": len(leads), "leads": leads}
