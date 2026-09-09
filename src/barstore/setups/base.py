"""Setup engine primitives — pure, no IO.

The unit of output is a TRADE, not a score. A setup either matches or it does not;
`strength` exists only to rank names that already matched, never to select them.
That ordering is the whole point: the previous composite ranked 5,920 names by a
weighted average and surfaced data outliers, because nothing ever asked "is this a
recognisable setup?" before asking "is this the highest number?"
"""
from __future__ import annotations

import math

from dataclasses import dataclass, field
from typing import Protocol

import pandas as pd


def metric(ctx: "SetupContext", name: str) -> float | None:
    """Read one indicator, treating a MISSING value as missing.

    NaN is not None, and that difference silently manufactured leads. When a metric
    computation fails, metrics.parquet stores NaN; a `None in (...)` guard therefore
    passes it through, every `value < threshold` comparison against NaN is False so
    the reject-if-below gate never fires, and `max(0.0, min(1.0, nan))` evaluates to
    1.0 — so a metric that failed to compute produced a MAXIMUM strength score.

    That is how the five highest-ranked leads in the system on 2026-09-04, including
    the single strongest, came to rest on an ADX that had crashed rather than one that
    was high. Three of the five had a true ADX under 14 against a gate of 20.
    """
    v = ctx.indicators.get(name)
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if not math.isfinite(f) else f


def rr_ratio(entry: float, stop: float, target: float, direction: str) -> float | None:
    """Reward-to-risk. None when risk is zero — never raises, never divides by zero."""
    if direction == "long":
        risk, reward = entry - stop, target - entry
    else:
        risk, reward = stop - entry, entry - target
    if risk <= 0:
        return None
    return reward / risk


def risk_in_atr(entry: float, stop: float, atr: float) -> float | None:
    """Stop distance in ATR units — how wide the stop is in this name's own terms."""
    if not atr:
        return None
    return abs(float(entry) - float(stop)) / float(atr)


@dataclass
class TradePlan:
    """Entry, stop and target. Everything downstream (size, R:R) derives from these."""
    direction: str
    entry: float
    stop: float
    target: float

    @property
    def risk_per_share(self) -> float:
        return abs(self.entry - self.stop)

    @property
    def reward_per_share(self) -> float:
        return abs(self.target - self.entry)

    @property
    def rr(self) -> float | None:
        return rr_ratio(self.entry, self.stop, self.target, self.direction)

    @property
    def is_valid(self) -> bool:
        """Stop and target must sit on the correct sides of entry, with non-zero risk."""
        if self.direction == "long":
            return self.stop < self.entry < self.target
        if self.direction == "short":
            return self.target < self.entry < self.stop
        return False


@dataclass
class SetupMatch:
    setup: str
    direction: str
    strength: float
    reasons: list[str]
    plan: TradePlan
    detail: dict = field(default_factory=dict)

    def __post_init__(self):
        # Reject a non-finite strength rather than clamp it. max(0.0, min(1.0, nan))
        # returns 1.0, which turned "one input was missing" into "the best possible
        # setup" and sorted those leads to the top of the list.
        s = float(self.strength)
        if not math.isfinite(s):
            raise ValueError(
                f"{self.setup}: strength is {self.strength!r} — a gate input was "
                "missing or non-finite; the setup must reject the name instead")
        self.strength = max(0.0, min(1.0, s))


@dataclass
class SetupContext:
    """Everything a setup needs to judge one ticker at one moment.

    `bars` is the ticker's daily history (oldest first). `atr` is in DOLLARS, not
    percent, so stop distances are directly comparable to price. `regime` carries the
    market state a setup may gate on.
    """
    ticker: str
    bars: pd.DataFrame
    atr: float
    indicators: dict = field(default_factory=dict)
    regime: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)

    def params_for(self, setup_name: str) -> dict:
        """Parameters for one setup.

        Two setups in the same bucket legitimately use the same key name for opposite
        meanings — `rsi_max` is a ceiling for an oversold bounce ("must be below 40")
        and an exhaustion guard for a continuation ("must be below 72"). Sharing one
        flat dict let the bounce's threshold silently disqualify every continuation,
        so parameters are namespaced by setup. Falls back to the flat dict when no
        namespace is present.
        """
        sub = self.params.get(setup_name)
        return sub if isinstance(sub, dict) else self.params

    @property
    def closes(self) -> pd.Series:
        return pd.Series(self.bars["close"], dtype="float64")

    @property
    def highs(self) -> pd.Series:
        return pd.Series(self.bars["high"], dtype="float64")

    @property
    def lows(self) -> pd.Series:
        return pd.Series(self.bars["low"], dtype="float64")

    @property
    def volumes(self) -> pd.Series:
        return pd.Series(self.bars["volume"], dtype="float64")

    @property
    def last_close(self) -> float:
        return float(self.closes.iloc[-1])


class Setup(Protocol):
    name: str
    bucket: int

    def detect(self, ctx: SetupContext) -> SetupMatch | None:
        ...
