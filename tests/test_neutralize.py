"""Factor neutralization and regime classification.

The lookahead test on regimes matters most: splitting IC by a regime label that used
future data would make every conditional result look excellent.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.neutralize import (demean_by_group, regress_out,
                                 neutralize_cross_section, neutralize_panel,
                                 classify_regimes, attach_regimes)


class TestDemeanByGroup:
    def test_removes_the_group_mean(self):
        v = pd.Series([10.0, 12.0, 20.0, 22.0])
        g = pd.Series(["A"] * 2 + ["B"] * 2)
        out = demean_by_group(v, g, min_group_size=2)
        assert out.tolist() == [-1.0, 1.0, -1.0, 1.0]

    def test_a_sector_wide_move_is_removed_entirely(self):
        """If every name in a sector fell 10%, no name in it looks weak afterwards."""
        v = pd.Series([-0.10] * 12 + [0.0] * 12)
        g = pd.Series(["Energy"] * 12 + ["Tech"] * 12)
        out = demean_by_group(v, g, min_group_size=10)
        assert out.abs().max() < 1e-9

    def test_relative_ordering_within_a_group_survives(self):
        v = pd.Series([1.0, 2.0, 3.0] + [10.0] * 9 + [50.0, 60.0, 70.0] + [55.0] * 9)
        g = pd.Series(["A"] * 12 + ["B"] * 12)
        out = demean_by_group(v, g, min_group_size=10)
        assert out.iloc[0] < out.iloc[1] < out.iloc[2]

    def test_small_groups_fall_back_to_the_overall_mean(self):
        """A two-name sector's mean IS those two names — demeaning would zero them."""
        v = pd.Series([1.0, 2.0] + [5.0] * 12)
        g = pd.Series(["Tiny"] * 2 + ["Big"] * 12)
        out = demean_by_group(v, g, min_group_size=10)
        assert out.iloc[0] != 0.0

    def test_missing_group_is_handled(self):
        out = demean_by_group(pd.Series([1.0, 2.0]), pd.Series([None, None]), 1)
        assert out.notna().all()


class TestRegressOut:
    def test_removes_a_linear_relationship(self):
        rng = np.random.default_rng(0)
        size = pd.Series(rng.normal(size=200))
        target = 3.0 * size + rng.normal(scale=0.01, size=200)
        resid = regress_out(target, pd.DataFrame({"size": size}))
        assert abs(np.corrcoef(resid, size)[0, 1]) < 0.05

    def test_keeps_the_orthogonal_component(self):
        rng = np.random.default_rng(1)
        size = pd.Series(rng.normal(size=200))
        signal = pd.Series(rng.normal(size=200))
        resid = regress_out(2.0 * size + signal, pd.DataFrame({"size": size}))
        assert np.corrcoef(resid, signal)[0, 1] > 0.9

    def test_too_few_observations_returns_the_input(self):
        t = pd.Series([1.0, 2.0, 3.0])
        out = regress_out(t, pd.DataFrame({"c": [1.0, 2.0, 3.0]}), min_obs=30)
        assert out.equals(t)

    def test_degenerate_controls_do_not_raise(self):
        rng = np.random.default_rng(2)
        t = pd.Series(rng.normal(size=50))
        const = pd.DataFrame({"c": [1.0] * 50})
        assert regress_out(t, const) is not None


def _cross_section(n=120, seed=3):
    rng = np.random.default_rng(seed)
    sectors = np.repeat(["Tech", "Energy", "Health", "Fin"], n // 4)
    sector_effect = pd.Series(sectors).map(
        {"Tech": 0.10, "Energy": -0.10, "Health": 0.0, "Fin": 0.05}).to_numpy()
    log_mcap = rng.normal(22, 2, size=n)
    idio = rng.normal(scale=0.02, size=n)
    return pd.DataFrame({
        "date": "d1", "ticker": [f"T{i}" for i in range(n)], "sector": sectors,
        "log_mcap": log_mcap, "beta": rng.normal(1.0, 0.3, size=n),
        "factor": sector_effect + 0.01 * (log_mcap - 22) + idio,
        "idio": idio,
    })


class TestNeutralizeCrossSection:
    def test_strips_the_sector_component(self):
        df = _cross_section()
        neu = neutralize_cross_section(df, "factor")
        by_sector = pd.DataFrame({"s": df["sector"], "v": neu}).groupby("s")["v"].mean()
        assert by_sector.abs().max() < 0.02, "sector means should be near zero after"

    def test_strips_the_size_component(self):
        df = _cross_section()
        neu = neutralize_cross_section(df, "factor")
        assert abs(np.corrcoef(neu.dropna(), df.loc[neu.dropna().index, "log_mcap"])[0, 1]) < 0.15

    def test_recovers_the_stock_specific_signal(self):
        """The whole point: what survives should be the idiosyncratic part."""
        df = _cross_section()
        neu = neutralize_cross_section(df, "factor")
        raw_corr = abs(np.corrcoef(df["factor"], df["idio"])[0, 1])
        neu_corr = abs(np.corrcoef(neu, df["idio"])[0, 1])
        assert neu_corr > raw_corr

    def test_works_without_optional_controls(self):
        df = _cross_section().drop(columns=["beta"])
        assert neutralize_cross_section(df, "factor", beta_col=None).notna().any()


class TestNeutralizePanel:
    def _panel(self):
        a = _cross_section(seed=4).assign(date="d1")
        b = _cross_section(seed=5).assign(date="d2")
        return pd.concat([a, b], ignore_index=True)

    def test_adds_a_neutralised_column_per_factor(self):
        out = neutralize_panel(self._panel(), ["factor"])
        assert "factor_neu" in out.columns and out["factor_neu"].notna().any()

    def test_neutralises_within_each_date_separately(self):
        """Pooling dates would let one day's sector move contaminate another's."""
        out = neutralize_panel(self._panel(), ["factor"])
        for _, g in out.groupby("date"):
            means = g.groupby("sector")["factor_neu"].mean()
            assert means.abs().max() < 0.02

    def test_leaves_the_raw_factor_untouched(self):
        p = self._panel()
        out = neutralize_panel(p, ["factor"])
        assert out["factor"].equals(p["factor"])


def _benchmark(n=900, seed=6):
    rng = np.random.default_rng(seed)
    # a long rise then a sharp fall, so both trend states occur
    closes = list(np.cumprod(1 + rng.normal(0.0008, 0.008, size=n // 2)) * 100)
    closes += list(closes[-1] * np.cumprod(1 + rng.normal(-0.0015, 0.02, size=n - n // 2)))
    return pd.DataFrame({"date": [f"d{i:04d}" for i in range(n)], "close": closes})


class TestClassifyRegimes:
    def test_labels_both_trend_states(self):
        r = classify_regimes(_benchmark())
        assert {"up", "down"} <= set(r["trend"])

    def test_labels_both_volatility_states(self):
        r = classify_regimes(_benchmark())
        assert {"low", "high"} <= set(r["vol"])

    def test_regime_combines_trend_and_vol(self):
        r = classify_regimes(_benchmark())
        known = r[(r["trend"] != "unknown") & (r["vol"] != "unknown")]
        assert (known["regime"] == known["trend"] + "/" + known["vol"]).all()

    def test_early_dates_are_unknown_not_guessed(self):
        r = classify_regimes(_benchmark())
        assert r.iloc[0]["trend"] == "unknown"

    def test_regime_uses_no_future_data(self):
        """A label computed with hindsight would make every conditional IC look great.

        Truncating the series must not change labels for the dates that remain.
        """
        b = _benchmark()
        full = classify_regimes(b)
        half = classify_regimes(b.iloc[:600])
        merged = full.iloc[:600].merge(half, on="date", suffixes=("_f", "_h"))
        assert (merged["trend_f"] == merged["trend_h"]).all()
        assert (merged["vol_f"] == merged["vol_h"]).all()


class TestAttachRegimes:
    def test_joins_labels_onto_the_panel(self):
        panel = pd.DataFrame({"date": ["d0500", "d0501"], "ticker": ["A", "B"]})
        out = attach_regimes(panel, classify_regimes(_benchmark()))
        assert "regime" in out.columns and len(out) == 2
