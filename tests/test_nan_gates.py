"""A metric that failed to compute must never satisfy a gate.

On 2026-09-04 the five highest-ranked leads in the system all rested on an ADX that
had CRASHED rather than one that was high, and three of them had a true ADX under 14
against a gate of 20. The chain had four links and every one of them is pinned here:

  1. adx() built an object-dtype Series (pd.NA) and raised inside .ewm();
     metrics.compute caught the failure and stored NaN.
  2. `float(nan)` is not None, so a `None in (...)` guard passed it through.
  3. `nan < 20.0` is False, so a reject-if-below-threshold gate never fired.
  4. `max(0.0, min(1.0, nan))` is 1.0, so the missing input scored MAXIMUM strength
     and sorted above every lead with real data.
"""
import math

import numpy as np
import pandas as pd
import pytest

from barstore.indicators.technical import adx, stochastic
from barstore.setups.base import SetupContext, SetupMatch, TradePlan, metric


def _ctx(**indicators):
    bars = pd.DataFrame({"open": [10.0] * 60, "high": [10.5] * 60,
                         "low": [9.5] * 60, "close": [10.0] * 60,
                         "volume": [1e6] * 60})
    return SetupContext(ticker="T", bars=bars, atr=0.5, indicators=indicators)


class TestNaNIsMissing:
    @pytest.mark.parametrize("bad", [float("nan"), np.nan, float("inf"), float("-inf")])
    def test_non_finite_reads_as_missing(self, bad):
        assert metric(_ctx(adx=bad), "adx") is None

    def test_none_reads_as_missing(self):
        assert metric(_ctx(adx=None), "adx") is None

    def test_absent_key_reads_as_missing(self):
        assert metric(_ctx(), "adx") is None

    def test_a_real_value_survives(self):
        assert metric(_ctx(adx=27.5), "adx") == 27.5

    def test_the_guard_that_failed(self):
        """`None in (...)` does not catch NaN — which is the whole bug."""
        assert None not in (1.0, float("nan"))          # the original guard passed
        assert metric(_ctx(adx=float("nan")), "adx") is None   # this one does not

    def test_the_comparison_that_failed(self):
        """A reject-if-below gate cannot reject NaN, so the read must."""
        assert not (float("nan") < 20.0)


class TestStrengthRejectsNonFinite:
    def test_nan_strength_raises_rather_than_clamping_to_one(self):
        plan = TradePlan("long", 10.0, 9.0, 12.0)
        with pytest.raises(ValueError, match="missing or non-finite"):
            SetupMatch(setup="s", direction="long", strength=float("nan"),
                       reasons=[], plan=plan)

    def test_the_clamp_that_produced_a_perfect_score(self):
        assert max(0.0, min(1.0, float("nan"))) == 1.0   # why NaN ranked first

    def test_a_real_strength_is_still_clamped(self):
        plan = TradePlan("long", 10.0, 9.0, 12.0)
        assert SetupMatch("s", "long", 1.7, [], plan).strength == 1.0
        assert SetupMatch("s", "long", -0.3, [], plan).strength == 0.0


class TestIndicatorsReturnFloatsNotCrashes:
    """pd.NA promotes a Series to object dtype and the next rolling/ewm call raises."""

    def _flat_stretch(self):
        """Bars with a run of no directional movement — plus_di + minus_di hits 0."""
        n = 120
        high = [10.0] * n
        low = [10.0] * n
        close = [10.0] * n
        for i in range(60, n):                 # give it some movement later
            high[i], low[i], close[i] = 10 + i * 0.01, 9.9 + i * 0.01, 10 + i * 0.005
        return (pd.Series(high), pd.Series(low), pd.Series(close))

    def test_adx_does_not_raise_on_a_flat_stretch(self):
        h, l, c = self._flat_stretch()
        v = adx(h, l, c)
        assert v is None or math.isfinite(v), f"adx returned {v!r}"

    def test_stochastic_does_not_raise_on_a_flat_stretch(self):
        h, l, c = self._flat_stretch()
        v = stochastic(h, l, c)
        assert v is None or math.isfinite(v["k"]), f"stochastic returned {v!r}"

    def test_adx_is_a_plain_float(self):
        n = 120
        rng = np.random.default_rng(3)
        close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.015, n))))
        high, low = close * 1.01, close * 0.99
        v = adx(high, low, close)
        assert v is not None and isinstance(v, float) and math.isfinite(v)


class TestNoNaNReachesTheGatesInProduction:
    def test_no_lead_rests_on_a_missing_gate_input(self):
        """Every momentum_continuation lead must have a real ADX at or above its gate."""
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        leads_p = os.path.join(root, "data", "leads_by_bucket.parquet")
        metrics_p = os.path.join(root, "data", "metrics.parquet")
        if not (os.path.exists(leads_p) and os.path.exists(metrics_p)):
            pytest.skip("no generated artifacts in this checkout")
        leads = pd.read_parquet(leads_p)
        m = pd.read_parquet(metrics_p)
        mc = leads[leads["setup"] == "momentum_continuation"]
        if mc.empty:
            pytest.skip("no momentum_continuation leads today")
        j = mc.merge(m[["ticker", "adx"]], on="ticker", how="left")
        bad = j[j["adx"].isna() | (j["adx"] < 20.0)]
        assert bad.empty, (
            "leads resting on a missing or sub-threshold ADX: "
            + ", ".join(f"{r.ticker}({r.adx})" for r in bad.itertuples()))


class TestNoStaleTickerReachesTheUniverse:
    """A delisted name must not produce a lead.

    The liquidity gate takes each ticker's last 20 bars regardless of WHEN they
    occurred, so a SPAC delisted in 2020 still shows 20 bars of healthy volume and
    passes. Five sat in the universe on 2026-09-04 and two produced leads. CMII, whose
    final bar is dated 2022-02-18, carried a 3-month return of +27,542% from a reverse
    split that was never adjusted, and no corporate action was recorded for it.
    """

    def test_no_lead_is_built_on_a_stale_bar(self):
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        leads_p = os.path.join(root, "data", "leads_by_bucket.parquet")
        bars_p = os.path.join(root, "data", "bars.parquet")
        if not (os.path.exists(leads_p) and os.path.exists(bars_p)):
            pytest.skip("no generated artifacts in this checkout")
        leads = pd.read_parquet(leads_p)
        if leads.empty:
            pytest.skip("no leads today")
        bars = pd.read_parquet(bars_p, columns=["ticker", "date"])
        last = bars.groupby("ticker")["date"].max()
        as_of = pd.Timestamp(leads["as_of"].iloc[0])
        j = leads.merge(last.rename("last_bar"), left_on="ticker",
                        right_index=True, how="left")
        j["stale_days"] = (as_of - pd.to_datetime(j["last_bar"])).dt.days
        bad = j[j["stale_days"] > 10]
        assert bad.empty, (
            "leads on tickers that have not traded recently: "
            + ", ".join(f"{r.ticker}(last {r.last_bar})" for r in bad.itertuples()))
