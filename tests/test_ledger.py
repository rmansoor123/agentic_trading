"""Evidence ledger — journaling, forward returns, trade simulation, expectancy.

The lookahead and still-open tests matter most. Recording an unfinished trade as a
zero, or entering at the signal-day close, would both make the ledger report better
results than reality — and the ledger's only value is that it cannot be overfitted.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.ledger import (GRID, JOURNAL_COLUMNS, journal_leads, horizon_returns,
                             simulate_trade, evaluate, summarize, decay_by_horizon)


def _bars(closes, start="2026-01-01", highs=None, lows=None, opens=None):
    n = len(closes)
    dates = pd.date_range(start, periods=n).astype(str)
    return pd.DataFrame({
        "date": dates,
        "open": opens if opens is not None else [c * 0.999 for c in closes],
        "high": highs if highs is not None else [c * 1.01 for c in closes],
        "low": lows if lows is not None else [c * 0.99 for c in closes],
        "close": closes,
        "volume": [1e6] * n,
    })


def _lead(**kw):
    base = {"as_of": "2026-01-01", "regime": "up/low", "bucket": 3,
            "bucket_name": "micro_swing", "ticker": "AAA", "sector": "Tech",
            "setup": "pullback_in_uptrend", "direction": "long", "strength": 0.5,
            "entry": 100.0, "stop": 95.0, "target": 115.0, "rr": 3.0,
            "risk_atr": 2.0, "reward_atr": 6.0, "atr_pct": 0.025,
            "dollar_volume": 1e8, "market_cap": 1e10}
    return {**base, **kw}


class TestJournalLeads:
    def test_produces_the_journal_schema(self):
        out = journal_leads(pd.DataFrame([_lead()]), "2026-01-02", "abc123")
        assert list(out.columns) == JOURNAL_COLUMNS

    def test_records_when_it_was_journaled_separately_from_the_data_date(self):
        """A weekend rebuild journals Friday's leads — the dates differ on purpose."""
        out = journal_leads(pd.DataFrame([_lead(as_of="2026-01-01")]), "2026-01-03")
        assert out.iloc[0]["as_of"] == "2026-01-01"
        assert out.iloc[0]["journaled_at"] == "2026-01-03"

    def test_records_provenance(self):
        """Without it, 'the setup stopped working' and 'we changed the setup' are
        indistinguishable later."""
        out = journal_leads(pd.DataFrame([_lead()]), "2026-01-02", code_version="v42")
        assert out.iloc[0]["code_version"] == "v42"

    def test_empty_input_yields_an_empty_frame_with_the_schema(self):
        out = journal_leads(pd.DataFrame(), "2026-01-02")
        assert out.empty and list(out.columns) == JOURNAL_COLUMNS


class TestHorizonReturns:
    def test_enters_at_the_next_open_not_the_signal_close(self):
        """The signal is only knowable after that close, so it is not a tradeable price."""
        bars = _bars([100.0, 110.0, 120.0], opens=[99.0, 105.0, 115.0])
        out = horizon_returns(bars, "2026-01-01", grid=(1,))
        assert out["entry_px"] == 105.0

    def test_computes_return_to_the_close_h_bars_later(self):
        bars = _bars([100.0, 110.0, 120.0], opens=[99.0, 100.0, 115.0])
        out = horizon_returns(bars, "2026-01-01", grid=(2,))
        assert out["fwd_2d"] == pytest.approx(120.0 / 100.0 - 1.0)

    def test_horizons_beyond_available_history_are_none_not_zero(self):
        bars = _bars([100.0, 110.0])
        out = horizon_returns(bars, "2026-01-01", grid=(1, 21))
        assert out["fwd_1d"] is not None and out["fwd_21d"] is None

    def test_no_future_bars_yields_nothing(self):
        bars = _bars([100.0])
        assert horizon_returns(bars, "2026-01-01")["entry_px"] is None


class TestSimulateTrade:
    def _trade(self, closes, **kw):
        bars = _bars(closes, **{k: v for k, v in kw.items()
                                if k in ("highs", "lows", "opens")})
        return simulate_trade(bars, "2026-01-01", 100.0,
                              kw.get("stop", 95.0), kw.get("target", 115.0))

    def test_exits_at_the_target_when_reached(self):
        r = self._trade([100.0, 105.0, 120.0], opens=[99.0, 100.0, 118.0],
                        highs=[101.0, 106.0, 121.0], lows=[99.0, 104.0, 117.0])
        assert r.exit_reason == "target" and r.r_multiple > 0

    def test_exits_at_the_stop_when_hit(self):
        r = self._trade([100.0, 90.0, 88.0], opens=[99.0, 100.0, 89.0],
                        highs=[101.0, 96.0, 90.0], lows=[99.0, 89.0, 87.0])
        assert r.exit_reason == "stop" and r.r_multiple < 0

    def test_a_stop_loses_about_one_R(self):
        r = self._trade([100.0, 90.0, 88.0], opens=[99.0, 100.0, 89.0],
                        highs=[101.0, 96.0, 90.0], lows=[99.0, 89.0, 87.0])
        assert r.r_multiple == pytest.approx(-1.0, abs=0.05)

    def test_a_bar_spanning_both_levels_is_recorded_as_a_stop(self):
        """Daily bars cannot say which came first; assuming the target would flatter
        every result systematically."""
        r = self._trade([100.0, 105.0], opens=[99.0, 100.0],
                        highs=[101.0, 120.0], lows=[99.0, 90.0])
        assert r.exit_reason == "stop"

    def test_still_running_trades_are_open_not_zero(self):
        """A lead published yesterday has no outcome. Recording 0 would drag every
        aggregate toward zero as the ledger grows."""
        r = simulate_trade(_bars([100.0, 101.0, 102.0]), "2026-01-01",
                           100.0, 95.0, 115.0, max_bars=63)
        assert r.exit_reason == "open" and r.r_multiple is None

    def test_exits_at_the_horizon_when_neither_level_is_touched(self):
        closes = [100.0] + [101.0] * 10
        r = simulate_trade(_bars(closes, highs=[c * 1.001 for c in closes],
                                 lows=[c * 0.999 for c in closes]),
                           "2026-01-01", 100.0, 95.0, 115.0, max_bars=5)
        assert r.exit_reason == "horizon" and r.bars_held == 5

    def test_no_forward_bars_is_open(self):
        assert simulate_trade(_bars([100.0]), "2026-01-01", 100.0, 95.0, 115.0
                              ).exit_reason == "open"


class TestEvaluate:
    def _setup(self, closes, **kw):
        journal = journal_leads(pd.DataFrame([_lead(**kw)]), "2026-01-02")
        return journal, {"AAA": _bars(closes)}

    def test_produces_one_row_per_evaluable_lead(self):
        j, b = self._setup([100.0] * 70)
        assert len(evaluate(j, b)) == 1

    def test_skips_leads_with_no_forward_bars(self):
        j, b = self._setup([100.0])
        assert evaluate(j, b).empty

    def test_stamps_every_grid_horizon(self):
        j, b = self._setup([100.0 + i for i in range(70)])
        row = evaluate(j, b).iloc[0]
        for h in GRID:
            assert f"fwd_{h}d" in row

    def test_computes_excess_return_against_the_benchmark(self):
        j, b = self._setup([100.0 + i for i in range(70)])
        bench = _bars([100.0] * 70)
        row = evaluate(j, b, benchmark=bench).iloc[0]
        assert row["excess_5d"] is not None

    def test_excess_is_none_without_a_benchmark(self):
        j, b = self._setup([100.0 + i for i in range(70)])
        assert evaluate(j, b).iloc[0]["excess_5d"] is None

    def test_missing_ticker_is_skipped_not_errored(self):
        j, _ = self._setup([100.0] * 70)
        assert evaluate(j, {}).empty


class TestSummarize:
    def _outcomes(self, r_multiples, buckets=None, reasons=None):
        n = len(r_multiples)
        return pd.DataFrame({
            "bucket": buckets or [3] * n, "setup": ["s"] * n, "regime": ["up/low"] * n,
            "r_multiple": r_multiples, "bars_held": [5] * n,
            "exit_reason": reasons or ["target"] * n,
        })

    def test_expectancy_is_positive_when_wins_outweigh_losses(self):
        s = summarize(self._outcomes([3.0, -1.0, -1.0, -1.0]))
        assert s.iloc[0]["expectancy_R"] == pytest.approx(0.0, abs=1e-9)

    def test_expectancy_is_negative_when_losses_dominate(self):
        assert summarize(self._outcomes([0.5, -1.0, -1.0])).iloc[0]["expectancy_R"] < 0

    def test_hit_rate_counts_only_closed_trades(self):
        """Including still-open trades would report a hit rate on unfinished bets."""
        o = self._outcomes([2.0, -1.0, np.nan])
        s = summarize(o)
        assert s.iloc[0]["closed"] == 2 and s.iloc[0]["open"] == 1
        assert s.iloc[0]["hit_rate"] == pytest.approx(0.5)

    def test_counts_exit_reasons(self):
        s = summarize(self._outcomes([2.0, -1.0, 0.3],
                                     reasons=["target", "stop", "horizon"]))
        row = s.iloc[0]
        assert row["targeted"] == 1 and row["stopped"] == 1 and row["timed_out"] == 1

    def test_groups_by_the_requested_column(self):
        s = summarize(self._outcomes([1.0, -1.0], buckets=[2, 3]), by="bucket")
        assert len(s) == 2

    def test_empty_input(self):
        assert summarize(pd.DataFrame()).empty


class TestDecayByHorizon:
    def test_reports_mean_return_at_each_grid_point(self):
        rows = []
        for i in range(5):
            r = {"bucket": 3}
            for h in GRID:
                r[f"fwd_{h}d"] = 0.01 * h
            rows.append(r)
        d = decay_by_horizon(pd.DataFrame(rows))
        assert d.iloc[0]["5d"] == pytest.approx(0.05)

    def test_counts_how_many_leads_have_each_horizon_filled(self):
        """Long horizons fill in later, so the sample size differs per column."""
        rows = [{"bucket": 3, **{f"fwd_{h}d": (0.01 if h <= 5 else np.nan) for h in GRID}}]
        d = decay_by_horizon(pd.DataFrame(rows))
        assert d.iloc[0]["5d_n"] == 1 and d.iloc[0]["21d_n"] == 0

    def test_empty_input(self):
        assert decay_by_horizon(pd.DataFrame()).empty


class TestGapThroughStop:
    """A stop already breached at the entry open was never a live trade at that level."""

    def test_a_gap_below_the_stop_is_not_a_normal_stop_fill(self):
        bars = _bars([100.0, 90.0, 88.0], opens=[99.0, 90.0, 89.0],
                     highs=[101.0, 92.0, 90.0], lows=[99.0, 88.0, 87.0])
        r = simulate_trade(bars, "2026-01-01", 100.0, 95.0, 115.0)
        assert r.exit_reason == "gap_through_stop"

    def test_a_normal_stop_still_reports_as_a_stop(self):
        bars = _bars([100.0, 90.0, 88.0], opens=[99.0, 100.0, 89.0],
                     highs=[101.0, 101.0, 90.0], lows=[99.0, 89.0, 87.0])
        r = simulate_trade(bars, "2026-01-01", 100.0, 95.0, 115.0)
        assert r.exit_reason == "stop" and r.r_multiple == pytest.approx(-1.0, abs=0.05)


class TestConviction:
    def test_journal_records_the_score_and_its_parts(self):
        out = journal_leads(pd.DataFrame([_lead(conviction=74, conviction_parts='{"fit": 10}')]),
                            "2026-01-02")
        assert out.iloc[0]["conviction"] == 74
        assert out.iloc[0]["conviction_parts"] == '{"fit": 10}'

    def test_older_rows_without_a_score_are_unscored(self):
        out = journal_leads(pd.DataFrame([_lead()]), "2026-01-02")
        assert pd.isna(out.iloc[0]["conviction"])
        o = evaluate(out, {"AAA": _bars([100 + i for i in range(30)])})
        assert o.iloc[0]["tier"] == "Unscored"

    def test_outcomes_carry_the_score_and_tier(self):
        j = journal_leads(pd.DataFrame([_lead(conviction=81)]), "2026-01-02")
        o = evaluate(j, {"AAA": _bars([100 + i for i in range(30)])})
        assert o.iloc[0]["conviction"] == 81 and o.iloc[0]["tier"] == "High" and o.iloc[0]["score_version"] == 1

    def test_by_conviction_reports_each_tier_at_each_horizon(self):
        from barstore.ledger import by_conviction
        o = pd.DataFrame({
            "tier": ["High", "High", "Low", "Low"], "direction": ["long", "short"] * 2,
            "excess_1d": [0.02, 0.00, -0.01, np.nan], "excess_3d": [0.03, 0.01, -0.02, -0.01],
            "excess_5d": [np.nan] * 4, "excess_10d": [np.nan] * 4,
            "excess_hold": [0.04, np.nan, np.nan, np.nan],
            "r_multiple": [1.0, -1.0, np.nan, -1.0]})
        t = by_conviction(o).set_index("tier")
        assert list(t.index) == ["High", "Low"]                 # tiers in order, empty dropped
        assert t.loc["High", "n"] == 2
        assert t.loc["High", "1d"] == pytest.approx(0.01) and t.loc["High", "1d_beat"] == 0.5
        assert t.loc["Low", "1d_n"] == 1
        assert t.loc["High", "hold"] == pytest.approx(0.04)
        assert t.loc["High", "closed"] == 2 and t.loc["High", "win_rate"] == 0.5
        s = by_conviction(o, by=["tier", "direction"])
        assert len(s) == 4
