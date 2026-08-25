"""Metrics -> leads: sizing, gating, ranking."""
import numpy as np
import pandas as pd
import pytest

from barstore.leads import RiskBudget, generate, LEAD_COLUMNS, _apply_caps
from barstore.setups.base import SetupMatch, TradePlan


class TestRiskBudget:
    def test_sizes_by_risk_per_share(self):
        b = RiskBudget(equity=100_000, risk_per_trade_pct=0.01)
        shares, dollars, risk = b.size(entry=100.0, stop=95.0)
        assert shares == 200          # $1,000 risk / $5 per share
        assert dollars == pytest.approx(20_000)
        assert risk == pytest.approx(1_000)

    def test_caps_position_size_even_when_the_stop_is_tight(self):
        """A very tight stop would otherwise buy an enormous position."""
        b = RiskBudget(equity=100_000, risk_per_trade_pct=0.01, max_position_pct=0.20)
        shares, dollars, _ = b.size(entry=100.0, stop=99.9)
        assert dollars <= 20_000

    def test_no_equity_means_no_sizing_rather_than_invented_numbers(self):
        assert RiskBudget(equity=None).size(100.0, 95.0) == (None, None, None)

    def test_zero_risk_is_not_sized(self):
        assert RiskBudget(equity=100_000).size(100.0, 100.0) == (None, None, None)

    def test_shares_are_whole(self):
        shares, _, _ = RiskBudget(equity=10_000).size(entry=33.0, stop=30.0)
        assert shares == float(int(shares))


def _lead(ticker, strength, sector="Tech"):
    return {c: None for c in LEAD_COLUMNS} | {
        "ticker": ticker, "strength": strength, "sector": sector, "setup": "s"}


class TestCaps:
    def _df(self, rows):
        return pd.DataFrame(rows, columns=LEAD_COLUMNS)

    def test_ranks_by_strength(self):
        out = _apply_caps(self._df([_lead("A", 0.2), _lead("B", 0.9)]),
                          RiskBudget(), top_n=10)
        assert out["ticker"].tolist() == ["B", "A"]

    def test_one_lead_per_ticker_keeps_the_strongest(self):
        out = _apply_caps(self._df([_lead("A", 0.2), _lead("A", 0.9)]),
                          RiskBudget(), top_n=10)
        assert out["ticker"].tolist() == ["A"] and out.iloc[0]["strength"] == 0.9

    def test_sector_cap_prevents_ten_correlated_positions(self):
        rows = [_lead(f"T{i}", 0.9 - i / 100, sector="Tech") for i in range(8)]
        out = _apply_caps(self._df(rows), RiskBudget(max_per_sector=3), top_n=10)
        assert len(out) == 3

    def test_sector_cap_is_per_sector_not_global(self):
        rows = ([_lead(f"T{i}", 0.9, sector="Tech") for i in range(4)]
                + [_lead(f"H{i}", 0.8, sector="Health") for i in range(4)])
        out = _apply_caps(self._df(rows), RiskBudget(max_per_sector=2), top_n=10)
        assert len(out) == 4

    def test_top_n_applies_after_the_sector_cap(self):
        rows = ([_lead(f"T{i}", 0.9, sector="Tech") for i in range(4)]
                + [_lead(f"H{i}", 0.8, sector="Health") for i in range(4)])
        out = _apply_caps(self._df(rows), RiskBudget(max_per_sector=3), top_n=2)
        assert len(out) == 2

    def test_empty_input_returns_empty(self):
        assert _apply_caps(self._df([]), RiskBudget(), top_n=5).empty


class _AlwaysMatches:
    name, bucket = "always", 3

    def detect(self, ctx):
        return SetupMatch("always", "long", 0.5, ["because"],
                          TradePlan("long", 100.0, 95.0, 115.0),
                          detail={"risk_atr": 1.0, "reward_atr": 3.0})


class _NeverMatches:
    name, bucket = "never", 3

    def detect(self, ctx):
        return None


def _metrics(tickers):
    return pd.DataFrame([{"ticker": t, "close": 100.0, "atr_pct": 0.02,
                          "adr_pct": 0.02, "sector": "Tech", "rsi": 50.0,
                          "dollar_volume": 1e8, "market_cap": 1e10} for t in tickers])


def _bars(n=60):
    return pd.DataFrame({"date": pd.date_range("2025-01-01", periods=n).astype(str),
                         "open": np.full(n, 100.0), "high": np.full(n, 101.0),
                         "low": np.full(n, 99.0), "close": np.full(n, 100.0),
                         "volume": np.full(n, 1e6)})


class TestGenerate:
    def _run(self, setups, tickers=("AAA", "BBB"), budget=None):
        return generate(_metrics(tickers), {t: _bars() for t in tickers},
                        {3: setups}, {3: {}},
                        budget or RiskBudget(equity=100_000), as_of="2026-08-21")

    def test_produces_a_lead_per_matching_ticker(self):
        out = self._run([_AlwaysMatches()])
        assert len(out) == 2 and set(out["ticker"]) == {"AAA", "BBB"}

    def test_no_matches_yields_an_empty_frame_with_the_right_columns(self):
        out = self._run([_NeverMatches()])
        assert out.empty and list(out.columns) == LEAD_COLUMNS

    def test_leads_carry_the_horizon_they_came_from(self):
        out = self._run([_AlwaysMatches()])
        assert out.iloc[0]["bucket"] == 3
        assert out.iloc[0]["bucket_name"] == "micro_swing"
        assert out.iloc[0]["horizon_label"] == "3–10 days"

    def test_leads_are_sized_when_equity_is_known(self):
        out = self._run([_AlwaysMatches()])
        r = out.iloc[0]
        assert r["shares"] == 200 and r["risk_dollars"] == pytest.approx(1000)
        assert r["risk_pct_of_equity"] == pytest.approx(0.01)

    def test_leads_are_unsized_but_still_valid_without_equity(self):
        out = self._run([_AlwaysMatches()], budget=RiskBudget(equity=None))
        r = out.iloc[0]
        assert r["shares"] is None and r["entry"] == 100.0 and r["rr"] == 3.0

    def test_lead_carries_its_rationale(self):
        assert "because" in self._run([_AlwaysMatches()]).iloc[0]["rationale"]

    def test_tickers_without_enough_bars_are_skipped(self):
        out = generate(_metrics(["AAA"]), {"AAA": _bars(n=5)}, {3: [_AlwaysMatches()]},
                       {3: {}}, RiskBudget(), as_of="2026-08-21")
        assert out.empty
