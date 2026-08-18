"""Deterministic rationale for a recommendation — plain-language evidence built
strictly from the signal math (no LLM). One line per strategy plus a synthesis."""

_LABELS = {"momentum": "momentum", "ma_crossover": "trend", "mean_reversion": "reversion"}


def _strength(contrib: float) -> str:
    a = abs(contrib)
    if a >= 70:
        return "strong"
    if a >= 40:
        return "moderate"
    return "weak"


def _synthesis(contributions: dict, direction: str) -> str:
    verb = {"BUY": "buy", "SELL": "sell"}.get(direction, "hold")
    ranked = sorted(contributions.items(), key=lambda kv: -abs(kv[1]))
    top = [_LABELS.get(s, s) for s, c in ranked if abs(c) >= 40]
    if not top:
        return f"Weak / mixed signals — marginal {verb}."
    if len(top) == 1:
        return f"Primarily a {top[0]} {verb}."
    return f"Primarily a {' + '.join(top[:2])} {verb}."


def build_rationale(rules: dict, contributions: dict, direction: str) -> dict:
    """Return {"lines": [str, ...], "synthesis": str}."""
    lines: list[str] = []
    contributions = contributions or {}

    m = rules.get("momentum")
    if m and "rank_pct" in m:
        pct = m["rank_pct"]
        ret = m.get("return", 0.0)
        s = _strength(contributions.get("momentum", 0.0))
        if ret >= 0:
            lines.append(f"Momentum · {s} · top {round((1 - pct) * 100)}% by 12-1 momentum "
                         f"({ret * 100:+.0f}%)")
        else:
            lines.append(f"Momentum · {s} · bottom {round(pct * 100)}% by 12-1 momentum "
                         f"({ret * 100:+.0f}%)")

    t = rules.get("ma_crossover")
    if t and "spread_pct" in t:
        sp = t["spread_pct"]
        s = _strength(contributions.get("ma_crossover", 0.0))
        updown = "above" if sp >= 0 else "below"
        trend = "uptrend" if sp >= 0 else "downtrend"
        lines.append(f"Trend · {s} · fast MA {abs(sp):.1f}% {updown} slow MA ({trend})")

    mr = rules.get("mean_reversion")
    if mr and "z" in mr:
        z = mr["z"]
        s = _strength(contributions.get("mean_reversion", 0.0))
        if z <= -1:
            lines.append(f"Mean-reversion · {s} · oversold, {abs(z):.1f}σ below its mean")
        elif z >= 1:
            lines.append(f"Mean-reversion · {s} · overbought, {z:.1f}σ above its mean")
        else:
            lines.append(f"Mean-reversion · neutral · z-score {z:+.1f} (near fair value)")

    return {"lines": lines, "synthesis": _synthesis(contributions, direction)}
