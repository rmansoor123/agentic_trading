"""Cross-sectional composite models for buckets 5-7 — pure, no IO.

Setups are wrong at these horizons and composites are wrong at short ones. A 30-day-plus
thesis is not a chart pattern; it is a claim that a name ranks well against its peers on
characteristics that persist. So buckets 5-7 rank the universe, and buckets 0-4 detect
patterns. Same platform, different method, declared per bucket in the horizon registry.

Everything the old composite got wrong is fixed here by construction:

* RANK normalisation, not z-scores. Raw z reached |75| on this universe, so one data
  outlier carried a whole category. Ranks are outlier-immune by definition.
* SECTOR-NEUTRAL ranking for value and quality, where sector effects dominate — without
  it "cheap" mostly means "is a bank".
* Composite divides by the weight of categories WITH DATA, so a name missing fundamentals
  is not silently dragged toward zero. Coverage is handled explicitly in confidence.
* CONFIDENCE is a geometric mean of agreement, breadth and coverage. No circular
  "strength" term: ranking by |score| and then scoring confidence by |score| percentile
  guarantees the top name looks confident regardless of whether anything agrees.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# (metric, category, orientation) — +1 higher is better, -1 lower is better.
# Orientation is per MODEL, not global: mom_126 is a positive at bucket 5 and still
# positive at 7, but the value block only appears where a multi-month thesis can pay.
MODEL_SPECS: dict[int, list[tuple[str, str, int]]] = {
    5: [  # position, 30-90d — classic cross-sectional factor horizon
        ("mom_12_1", "momentum", 1), ("mom_63", "momentum", 1), ("mom_126", "momentum", 1),
        # `ma_cross` was here alongside `pct_52w`. Measured 2026-08-30: they correlate
        # 0.77 cross-sectionally — both answer "how far up is this name" — so the
        # category counted one signal twice. pct_52w retained (better IC); ma_cross cut.
        ("trend_template", "trend", 1), ("pct_52w", "trend", 1),
        ("rs_spy", "relative", 1), ("rs_sector", "relative", 1),
        ("roe", "quality", 1), ("profit_margin", "quality", 1), ("eps_growth", "quality", 1),
        ("analyst", "analyst", 1),
        # Low-volatility anomaly. atr_pct has the largest and most consistent |IC| in
        # the whole library (-0.023, stable across 1/5/21/63d) and was previously used
        # only for position sizing — a signal we computed and discarded.
        ("atr_pct", "low_volatility", -1),
    ],
    6: [  # extended, 90d-6mo — momentum plus quality and the first value tilt
        ("mom_126", "momentum", 1), ("mom_12_1", "momentum", 1),
        ("trend_template", "trend", 1),
        ("rs_spy", "relative", 1),
        ("roe", "quality", 1), ("profit_margin", "quality", 1), ("eps_growth", "quality", 1),
        ("pe", "value", -1), ("pb", "value", -1),
        ("analyst", "analyst", 1),
        ("atr_pct", "low_volatility", -1),
    ],
    7: [  # investment, 6mo+ — value and quality dominate; momentum decays out
        ("pe", "value", -1), ("pb", "value", -1), ("ps", "value", -1),
        ("peg", "value", -1), ("ev_ebitda", "value", -1),
        ("roe", "quality", 1), ("profit_margin", "quality", 1), ("eps_growth", "quality", 1),
        ("dividend_yield", "income", 1),
        ("analyst", "analyst", 1),
        ("mom_126", "momentum", 1),
        ("atr_pct", "low_volatility", -1),
    ],
}

# Categories whose raw values are dominated by sector membership.
SECTOR_NEUTRAL_CATEGORIES = ("value", "quality")

# Weights are a reasoned prior, NOT fitted to IC — estimated ICs are noisy and fitting
# weights to them overfits fast. low_volatility enters at 0.5: it has the best measured
# IC, but a single measurement on one window does not justify making it dominant.
DEFAULT_WEIGHTS: dict[int, dict[str, float]] = {
    5: {"momentum": 1.0, "trend": 1.0, "relative": 1.0, "quality": 0.5, "analyst": 0.5,
        "low_volatility": 0.5},
    6: {"momentum": 1.0, "trend": 0.5, "relative": 1.0, "quality": 1.0, "value": 0.5,
        "analyst": 0.5, "low_volatility": 0.5},
    7: {"value": 1.0, "quality": 1.0, "income": 0.5, "analyst": 0.5, "momentum": 0.5,
        "low_volatility": 0.5},
}


@dataclass
class ScoreResult:
    ticker: str
    score: float
    confidence: float
    category_scores: dict = field(default_factory=dict)
    contributions: dict = field(default_factory=dict)
    coverage: float = 0.0
    agreement: float = 0.0
    breadth: float = 0.0


def rank_normalize(values: dict[str, float]) -> dict[str, float]:
    """Map values onto [-1, 1] by rank. Ties share the average of their positions.

    Scale-free and outlier-immune: the largest value gets +1 whether it exceeds the
    median by 2x or by 2000x, which is the entire point after raw z-scores reached |75|.
    """
    n = len(values)
    if n == 0:
        return {}
    if n == 1:
        return {k: 0.0 for k in values}
    order = sorted(values.items(), key=lambda kv: kv[1])
    out, i = {}, 0
    while i < len(order):
        j = i
        while j < len(order) and order[j][1] == order[i][1]:
            j += 1
        pos = (i + j - 1) / 2.0
        for k in range(i, j):
            out[order[k][0]] = (pos / (n - 1)) * 2 - 1
        i = j
    return out


def sector_neutral_rank(values: dict[str, float], sectors: dict[str, str],
                        min_sector_size: int = 10) -> dict[str, float]:
    """Rank within sector; fall back to a global rank for thin or unknown sectors.

    A two-name sector would otherwise manufacture a +1 and a -1 out of nothing.
    """
    groups: dict[str, dict[str, float]] = {}
    for t, v in values.items():
        groups.setdefault(sectors.get(t) or "", {})[t] = v
    out, spill = {}, {}
    for sector, members in groups.items():
        if sector and len(members) >= min_sector_size:
            out.update(rank_normalize(members))
        else:
            spill.update(members)
    if spill:
        out.update(rank_normalize(spill))
    return out


def score_universe(matrix: dict, spec: list, weights: dict,
                   sectors: dict | None = None,
                   min_sector_size: int = 10,
                   neutral_band: float = 0.2,
                   min_coverage: float = 0.5) -> dict[str, ScoreResult]:
    """Rank-normalise each factor, average within category, weight across categories."""
    tickers = list(matrix)
    if not tickers:
        return {}
    sectors = sectors or {}

    signed: dict[str, dict[str, float]] = {t: {} for t in tickers}
    for name, category, orientation in spec:
        present = {t: float(matrix[t][name]) for t in tickers
                   if matrix[t].get(name) is not None}
        if not present:
            continue
        normed = (sector_neutral_rank(present, sectors, min_sector_size)
                  if category in SECTOR_NEUTRAL_CATEGORIES else rank_normalize(present))
        for t, v in normed.items():
            signed[t][name] = orientation * v

    cat_of = {name: cat for name, cat, _ in spec}
    n_factors = len(spec)
    out = {}
    for t in tickers:
        contribs = signed[t]
        cats: dict[str, list[float]] = {}
        for name, v in contribs.items():
            cats.setdefault(cat_of[name], []).append(v)
        cat_scores = {c: sum(v) / len(v) for c, v in cats.items()}

        # Divide by PRESENT weight, so a name missing a whole category is not silently
        # shrunk toward zero — missing data is reported by `coverage` instead.
        present_weight = sum(weights.get(c, 0.0) for c in cat_scores)
        score = (sum(weights.get(c, 0.0) * s for c, s in cat_scores.items()) / present_weight
                 if present_weight else 0.0)

        active = [v for v in contribs.values() if abs(v) >= neutral_band]
        sign = 1.0 if score > 0 else (-1.0 if score < 0 else 0.0)
        agreement = (sum(1 for v in active if (v > 0) == (sign > 0)) / len(active)
                     if active and sign else 0.0)
        breadth = (sum(1 for s in cat_scores.values() if (s > 0) == (sign > 0)) / len(cat_scores)
                   if cat_scores and sign else 0.0)
        coverage = len(contribs) / n_factors if n_factors else 0.0
        # Coverage multiplies OUTSIDE the root. Folding it in lets a cube root
        # compress it upward — a name with 1 of 11 factors scored 45, which reads as
        # moderately confident about a name we know almost nothing about.
        confidence = (100.0 * coverage * (agreement * breadth) ** 0.5
                      if min(agreement, breadth, coverage) > 0 else 0.0)

        # A name too sparsely covered to judge is not ranked at all. This is a gate,
        # not a discount: half the factors missing is missing data, not a weak signal.
        if coverage < min_coverage:
            continue
        out[t] = ScoreResult(ticker=t, score=score, confidence=confidence,
                             category_scores=cat_scores, contributions=contribs,
                             coverage=coverage, agreement=agreement, breadth=breadth)
    return out
