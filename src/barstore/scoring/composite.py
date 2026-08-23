"""Cross-sectional composite scoring over a universe factor matrix — pure."""
from __future__ import annotations

import bisect

# (name, category, orientation, norm)  norm: "z" (z-score) or "pct" (percentile)
FACTOR_SPEC = [
    ("trend_template", "trend", 1, "z"),
    ("ma_cross", "trend", 1, "z"),
    ("macd", "trend", 1, "z"),
    ("adx_dir", "trend", 1, "z"),
    ("mom_1m", "momentum", 1, "z"),
    ("mom_3m", "momentum", 1, "z"),
    ("mom_6m", "momentum", 1, "z"),
    ("rs_percentile", "momentum", 1, "pct"),
    ("rs_spy", "momentum", 1, "z"),
    ("rs_sector", "momentum", 1, "z"),
    ("ensemble_signal", "momentum", 1, "z"),
    ("obv_slope", "volume", 1, "z"),
    ("vol_vs_avg", "volume", 1, "z"),
    ("pct_52w", "volatility", 1, "z"),
    ("rsi", "volatility", -1, "z"),
    ("stochastic", "volatility", -1, "z"),
    ("bollinger_pctb", "volatility", -1, "z"),
    ("pe", "value", -1, "z"),
    ("peg", "value", -1, "z"),
    ("pb", "value", -1, "z"),
    ("ps", "value", -1, "z"),
    ("ev_ebitda", "value", -1, "z"),
    ("roe", "quality_growth", 1, "z"),
    ("profit_margin", "quality_growth", 1, "z"),
    ("eps_growth", "quality_growth", 1, "z"),
    ("dividend_yield", "quality_growth", 1, "z"),
    ("analyst_upside", "analyst", 1, "z"),
]


def _zscores(values: dict[str, float]) -> dict[str, float]:
    xs = list(values.values())
    n = len(xs)
    if n == 0:
        return {}
    mean = sum(xs) / n
    var = sum((x - mean) ** 2 for x in xs) / n
    std = var ** 0.5
    if std == 0:
        return {k: 0.0 for k in values}
    return {k: (v - mean) / std for k, v in values.items()}


def _percentiles(values: dict[str, float]) -> dict[str, float]:
    # rank -> [-1, 1]; tied values share the average of their rank positions
    n = len(values)
    if n <= 1:
        return {k: 0.0 for k in values}
    order = sorted(values.items(), key=lambda kv: kv[1])
    result = {}
    i = 0
    while i < len(order):
        j = i
        while j < len(order) and order[j][1] == order[i][1]:
            j += 1
        avg_pos = (i + j - 1) / 2.0
        for k in range(i, j):
            result[order[k][0]] = (avg_pos / (n - 1)) * 2 - 1
        i = j
    return result


def _percentile_rank(sorted_vals, x) -> float:
    # fraction of values <= x, in [0, 1]
    return bisect.bisect_right(sorted_vals, x) / max(1, len(sorted_vals))


def score_universe(matrix, category_weights, conf) -> dict:
    neutral_z = conf.get("neutral_z", 0.25)
    a_w = conf.get("agreement_weight", 0.5)
    s_w = conf.get("strength_weight", 0.5)
    tickers = list(matrix)

    # 1) per-factor cross-sectional normalization -> signed contribution
    signed: dict[str, dict[str, float]] = {t: {} for t in tickers}
    for name, _cat, orient, norm in FACTOR_SPEC:
        present = {t: float(matrix[t][name]) for t in tickers
                   if matrix[t].get(name) is not None}
        if not present:
            continue
        normed = _percentiles(present) if norm == "pct" else _zscores(present)
        for t, z in normed.items():
            signed[t][name] = orient * z

    cat_of = {name: cat for name, cat, _o, _n in FACTOR_SPEC}
    weight_sum = sum(category_weights.values()) or 1.0

    # 2) category scores + composite
    raw = {}
    for t in tickers:
        cats: dict[str, list[float]] = {}
        for name, val in signed[t].items():
            cats.setdefault(cat_of[name], []).append(val)
        cat_scores = {c: (sum(v) / len(v)) for c, v in cats.items()}
        composite = sum(category_weights.get(c, 0.0) * cat_scores.get(c, 0.0)
                        for c in category_weights) / weight_sum
        raw[t] = (composite, cat_scores)

    # 3) strength = percentile rank of |composite| across the universe
    mags = sorted(abs(raw[t][0]) for t in tickers)

    out = {}
    for t in tickers:
        composite, cat_scores = raw[t]
        contribs = signed[t]
        # agreement: factors whose sign matches the composite, among non-neutral ones
        active = [v for v in contribs.values() if abs(v) >= neutral_z]
        sign = 1.0 if composite > 0 else (-1.0 if composite < 0 else 0.0)
        agree = (sum(1 for v in active if (v > 0) == (sign > 0)) / len(active)
                 if active and sign != 0 else 0.0)
        strength = _percentile_rank(mags, abs(composite))
        confidence = max(0.0, min(100.0, 100.0 * (a_w * agree + s_w * strength)))
        out[t] = {
            "composite": composite,
            "confidence": confidence,
            "direction": "BUY" if composite > 0 else ("SELL" if composite < 0 else "HOLD"),
            "category_scores": cat_scores,
            "contributions": contribs,
            "agreement": agree,
        }
    return out
