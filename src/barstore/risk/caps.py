def apply_caps(weights: dict[str, float], max_position: float,
               max_total: float) -> dict[str, float]:
    """Clamp each weight to max_position; scale the whole book down if the total
    exceeds max_total (REQ-6.1)."""
    capped = {t: min(w, max_position) for t, w in weights.items()}
    total = sum(capped.values())
    if total > max_total and total > 0:
        scale = max_total / total
        capped = {t: w * scale for t, w in capped.items()}
    return capped
