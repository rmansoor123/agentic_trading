"""Bucket 3 (3-10 day) setups.

PullbackInUptrend is the classic swing setup: a name in a confirmed uptrend that has
pulled back a modest amount on drying volume and contracting range, offering entry near
support with a stop below structure.

THRESHOLDS HERE ARE PROVISIONAL. They are conventional numbers, not measured ones, and
must be calibrated against history before any lead built on them is published. The
tests below pin the *logic*, not the constants — each threshold is passed in.
"""
import numpy as np
import pandas as pd
import pytest

from barstore.setups.base import SetupContext
from barstore.setups.micro_swing import PullbackInUptrend

_P = {"pullback_min": 0.03, "pullback_max": 0.12, "dryup_max": 0.90,
      "contraction_max": 0.95, "rsi_min": 35.0, "rsi_max": 58.0,
      "stop_atr_buffer": 0.25, "min_risk_atr": 0.5, "max_risk_atr": 3.0,
      "swing_low_window": 10, "high_window": 20,
      "measured_move_mult": 1.0, "min_rr": 1.5, "max_reward_atr": 4.0}


def _uptrend_bars(n=260, start=50.0, drift=0.004, pullback_pct=0.06, seed=0):
    """A clean uptrend that pulls back `pullback_pct` from its 20-day high at the end."""
    rng = np.random.default_rng(seed)
    closes = [start]
    for _ in range(n - 1):
        closes.append(closes[-1] * (1 + drift + rng.normal(0, 0.002)))
    closes = np.array(closes)
    # A tradeable pullback declines and then STABILISES — 8 bars down, 3 bars basing.
    # Modelling it as a straight decline into the last bar meant the swing low sat
    # directly under the entry, so the structural stop came out at 0.45 ATR and the
    # risk gate correctly rejected it: you do not buy a name still making new lows.
    peak = closes[-12]
    for i in range(8):
        closes[-11 + i] = peak * (1 - pullback_pct * (i + 1) / 8)
    trough = peak * (1 - pullback_pct)
    for i, lift in enumerate((0.006, 0.011, 0.015)):
        closes[-3 + i] = trough * (1 + lift)
    # a genuine pullback contracts its range; the earlier constant 2% band modelled
    # nothing and made the contraction gate untestable
    band = np.concatenate([np.full(n - 6, 0.010), np.full(6, 0.004)])
    highs = closes * (1 + band)
    lows = closes * (1 - band)
    vols = np.concatenate([np.full(n - 6, 1_000_000.0), np.full(6, 600_000.0)])
    return pd.DataFrame({"date": pd.date_range("2025-01-01", periods=n).astype(str),
                         "open": closes, "high": highs, "low": lows,
                         "close": closes, "volume": vols})


def _ctx(bars, rsi=45.0, atr=None, regime=None):
    atr = atr if atr is not None else float(bars["close"].iloc[-1]) * 0.02
    return SetupContext(ticker="TEST", bars=bars, atr=atr,
                        indicators={"rsi": rsi, "atr_pct": 0.02}, regime=regime or {"trend": "up"},
                        params=_P)


class TestPullbackInUptrend:
    def setup_method(self):
        self.s = PullbackInUptrend()

    def test_matches_a_textbook_pullback(self):
        m = self.s.detect(_ctx(_uptrend_bars()))
        assert m is not None
        assert m.setup == "pullback_in_uptrend" and m.direction == "long"

    def test_produces_a_valid_trade_plan(self):
        m = self.s.detect(_ctx(_uptrend_bars()))
        assert m.plan.is_valid, f"stop {m.plan.stop} entry {m.plan.entry} target {m.plan.target}"
        assert m.plan.rr is not None and m.plan.rr > 0

    def test_stop_sits_below_the_recent_swing_low(self):
        bars = _uptrend_bars()
        m = self.s.detect(_ctx(bars))
        swing_low = float(bars["low"].tail(_P["swing_low_window"]).min())
        assert m.plan.stop < swing_low

    def test_target_is_a_measured_move_beyond_the_prior_high(self):
        """Trend continuation, not gap-fill: prior high + the pullback's own height."""
        bars = _uptrend_bars()
        m = self.s.detect(_ctx(bars))
        prior_high = float(bars["close"].tail(_P["high_window"]).max())
        assert m.plan.target > prior_high

    def test_rejects_a_target_the_holding_period_cannot_reach(self):
        """A 3-10 day trade cannot deliver a 20-ATR move; R:R must not be bought with
        an unreachable objective."""
        bars = _uptrend_bars()
        ctx = _ctx(bars)
        ctx.params = {**_P, "max_reward_atr": 0.1}
        assert self.s.detect(ctx) is None

    def test_rejects_a_trade_whose_reward_does_not_justify_its_risk(self):
        bars = _uptrend_bars()
        ctx = _ctx(bars)
        ctx.params = {**_P, "min_rr": 99.0}
        assert self.s.detect(ctx) is None

    def test_explains_itself(self):
        m = self.s.detect(_ctx(_uptrend_bars()))
        assert len(m.reasons) >= 3

    # ---- rejections ----

    def test_rejects_a_downtrend(self):
        bars = _uptrend_bars(drift=-0.004)
        assert self.s.detect(_ctx(bars)) is None

    def test_rejects_a_pullback_that_is_too_shallow(self):
        assert self.s.detect(_ctx(_uptrend_bars(pullback_pct=0.005))) is None

    def test_rejects_a_pullback_that_is_too_deep(self):
        assert self.s.detect(_ctx(_uptrend_bars(pullback_pct=0.35))) is None

    def test_rejects_when_volume_is_expanding_into_the_pullback(self):
        bars = _uptrend_bars()
        bars.loc[bars.index[-6:], "volume"] = 3_000_000.0     # heavy selling
        assert self.s.detect(_ctx(bars)) is None

    def test_rejects_when_rsi_is_outside_the_band(self):
        bars = _uptrend_bars()
        assert self.s.detect(_ctx(bars, rsi=75.0)) is None
        assert self.s.detect(_ctx(bars, rsi=20.0)) is None

    def test_rejects_when_the_resulting_stop_is_absurdly_wide(self):
        bars = _uptrend_bars()
        tiny_atr = float(bars["close"].iloc[-1]) * 0.0005      # stop becomes many ATRs away
        assert self.s.detect(_ctx(bars, atr=tiny_atr)) is None

    def test_rejects_insufficient_history(self):
        assert self.s.detect(_ctx(_uptrend_bars(n=30))) is None

    def test_strength_is_within_unit_interval(self):
        m = self.s.detect(_ctx(_uptrend_bars()))
        assert 0.0 <= m.strength <= 1.0
