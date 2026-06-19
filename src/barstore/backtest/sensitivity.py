from dataclasses import dataclass


@dataclass
class SensitivityReport:
    metrics: dict           # frozenset(param items) -> metric value
    fragile: bool           # True if performance collapses outside a narrow setting


def is_significant(result, min_trades: int) -> bool:
    """REQ-5.6: refuse to trust a result with too few trades."""
    return result.num_trades >= min_trades


def parameter_sensitivity(build_strategy, grid, engine, constructor, cost_model,
                          start, end, metric=lambda r: r.net_return, threshold: float = 0.5):
    """Run the backtest across each parameter combo; report the metric per combo and
    flag a fragile (single-setting) result (REQ-5.5).

    `grid` is a list of param dicts. `build_strategy(**combo)` returns a Strategy.
    """
    metrics = {}
    for combo in grid:
        strat = build_strategy(**combo)
        res = engine.run(strat, constructor, cost_model, start, end)
        metrics[frozenset(combo.items())] = metric(res)

    vals = list(metrics.values())
    spread = max(vals) - min(vals)
    scale = max((abs(v) for v in vals), default=0.0)
    fragile = scale > 0 and spread > threshold * scale
    return SensitivityReport(metrics=metrics, fragile=fragile)
