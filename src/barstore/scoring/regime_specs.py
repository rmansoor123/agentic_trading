"""Regime-conditional factor orientation — pure, no IO.

Measured 2026-08-30: every factor's IC spread ACROSS regimes exceeds its average IC,
most by several times. `atr_pct` runs +0.031 in falling volatile markets and -0.025 in
rising volatile ones; `pct_52w` runs +0.019 in calm uptrends and -0.030 in down/high.
Averaging those to a single number is what made the factor library look like noise.

So orientation becomes a function of market state rather than a constant.

Three rules keep this from becoming curve-fitting:

1. **Only flip where the evidence is large.** A factor whose regime ICs differ by less
   than `MIN_FLIP_IC` keeps its base orientation everywhere. Small differences on 1,245
   days are noise, and flipping on them fits the sample.

2. **Fall back, never guess.** `down/low` occurred on 4 trading days in five years — no
   IC is estimable there. Unknown or unmeasured regimes use the base orientation, which
   is the behaviour the system already had.

3. **Never zero a factor out.** A regime-specific orientation of 0 would silently drop a
   factor from its category and change the composite's denominator. Orientation is +1 or
   -1 only; suppression is a separate decision, made by the setup layer.

The table below is EVIDENCE, not preference — each entry cites the measured IC. Rerun
`scripts/evaluate_factors_neutral.py` to reproduce, and update this file with the log
entry rather than editing values in place.
"""
from __future__ import annotations

# Minimum |IC| difference between regimes before a factor is allowed to flip sign.
# 0.02 is roughly the size of a "normal" equity factor IC, so a flip has to be worth at
# least as much as an entire ordinary signal before we act on it.
MIN_FLIP_IC = 0.02

# factor -> {regime: orientation}. Regimes are "trend/vol" from neutralize.classify_regimes.
# Only factors with a measured spread >= MIN_FLIP_IC appear here; everything else keeps
# the base orientation declared in MODEL_SPECS.
REGIME_ORIENTATION: dict[str, dict[str, int]] = {
    # IC: down/high +0.0307, up/high -0.0246, up/low +0.0123  (spread 0.055)
    # High volatility outperforms when the market is falling and underperforms when it
    # is rising — so the low-vol tilt is only correct in rising volatile markets.
    "atr_pct": {"down/high": +1, "up/high": -1, "up/low": +1},

    # IC: down/high -0.0303, up/high -0.0048, up/low +0.0192  (spread 0.050)
    # Proximity to 52-week highs pays in calm uptrends and is punished in falling
    # volatile markets — the classic momentum crash.
    "pct_52w": {"down/high": -1, "up/high": -1, "up/low": +1},

    # IC: down/high -0.0335, up/high +0.0126, up/low -0.0039  (spread 0.046)
    # Buying pullbacks works in rising markets and is actively harmful in falling
    # volatile ones, which is what a trader would expect and what an unconditional
    # model cannot express.
    "pullback_20d": {"down/high": -1, "up/high": +1, "up/low": -1},

    # IC: down/high -0.0153, up/high -0.0083, up/low +0.0166  (spread 0.032)
    "ma_cross": {"down/high": -1, "up/high": -1, "up/low": +1},
}


def orientation_for(factor: str, base: int, regime: str | None) -> int:
    """Orientation for `factor` in `regime`, falling back to `base`.

    `base` is the orientation declared in MODEL_SPECS. It is used whenever the factor
    has no regime table, the regime is unknown, or that regime was never measured —
    which keeps an unmeasured state behaving exactly as the system did before.
    """
    table = REGIME_ORIENTATION.get(factor)
    if not table or not regime:
        return base
    return table.get(regime, base)


def applied_flips(regime: str | None) -> dict[str, int]:
    """Factors whose orientation differs from the table's most common value in `regime`.

    For display: it answers "what is today's regime changing?" without the reader
    needing to diff two specs.
    """
    if not regime:
        return {}
    return {f: t[regime] for f, t in REGIME_ORIENTATION.items() if regime in t}


def spec_for_regime(spec: list[tuple[str, str, int]],
                    regime: str | None) -> list[tuple[str, str, int]]:
    """A MODEL_SPEC with orientations resolved for one regime."""
    return [(name, category, orientation_for(name, base, regime))
            for name, category, base in spec]
