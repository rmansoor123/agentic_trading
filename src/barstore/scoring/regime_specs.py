"""Regime-conditional factor orientation — pure, no IO.

Factor orientation can depend on market state rather than being a constant — but only
where that dependence SURVIVES A WALK-FORWARD SPLIT.

In-sample every factor looked strongly regime-dependent: `atr_pct` measured +0.031 in
falling volatile markets against -0.025 in rising volatile ones, spreads several times
larger than the average IC. Fitting a table to that and validating it (2026-08-30,
4 purged folds) kept exactly ONE of four factors. For the other three, every fold
independently derived the OPPOSITE sign to the full-sample fit — the in-sample regime
ICs were real but did not persist.

That is the cautionary result this module exists to encode: strong in-sample regime
structure is easy to find and mostly does not hold.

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
    # WALK-FORWARD VALIDATED 2026-08-30 (scripts/validate_regimes.py, 4 purged folds).
    # Out-of-sample |IC| 0.0077 fixed -> 0.0283 with regime orientation, better in 3 of
    # 4 folds, and every fold's train-derived table agreed on the direction of each flip.
    "ma_cross": {"down/high": -1, "up/high": +1, "up/low": -1},

    # REMOVED after walk-forward validation:
    #
    #   atr_pct       fixed |IC| 0.0272 -> regime 0.0209, better in 0 of 4 folds
    #   pct_52w       fixed |IC| 0.0084 -> regime 0.0114, better in 1 of 4
    #   pullback_20d  fixed |IC| 0.0160 -> regime 0.0163, better in 1 of 4
    #
    # All three were fitted on the full five years and every fold independently derived
    # the OPPOSITE sign to the one that fit was giving — atr_pct up/low came out -1 out
    # of sample against the +1 the in-sample table asserted, and pct_52w up/high came out
    # +1 against -1. The in-sample regime ICs were real; they simply did not persist,
    # which is exactly what walk-forward exists to catch. These factors keep their base
    # orientation until there is evidence that survives a split.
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
