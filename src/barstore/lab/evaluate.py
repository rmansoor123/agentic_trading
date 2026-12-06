"""Run the pass bar for every registered signal, at every bucket's horizon, on each side.

Each row also carries mean_vs_spy (spec section 2): the leg's mean forward return minus
SPY's over the same window (short side sign-flipped), when SPY forward returns are given.

A signal is ranked once per date (from what was known then) and that ranking is reused
for every horizon. The main horizon decides pass/fail; the robustness horizons are
reported alongside so a signal that only works at one exact holding period is visible.
"""
from __future__ import annotations

import json
import math

import pandas as pd

from barstore.factoreval import factor_correlation
from barstore.lab.legs import leg_series, leg_vs_benchmark, signal_ranks
from barstore.lab.registry import BUCKET_HORIZONS, SIDES, Registry, Signal
from barstore.lab.verdict import PassBar, judge, pass_t

RESULT_COLUMNS = ["signal", "family", "column", "orientation", "bucket", "side", "horizon",
                  "n_dates", "mean", "t", "periods", "positive_periods", "up_mean", "up_n",
                  "down_mean", "down_n", "robustness", "passed", "reasons", "mean_vs_spy"]


def _finite(x) -> float | None:
    x = float(x)
    return x if math.isfinite(x) else None


def evaluate_signal(panel: pd.DataFrame, sig: Signal, regime: pd.Series,
                    bar: PassBar = PassBar(),
                    spy_fwd: pd.DataFrame | None = None) -> list[dict]:
    """`spy_fwd`: SPY forward returns, index date, one column per horizon
    (panel.benchmark_forward_returns)."""
    ranks = signal_ranks(panel, sig.column, sig.orientation)
    legs: dict[int, pd.DataFrame] = {}

    def leg(h: int) -> pd.DataFrame:
        if h not in legs:
            legs[h] = leg_series(panel, ranks, h)
        return legs[h]

    vs_spy: dict[int, pd.DataFrame] = {}

    def spy_mean(h: int, side: str) -> float:
        if spy_fwd is None or h not in spy_fwd.columns:
            return float("nan")
        if h not in vs_spy:
            vs_spy[h] = leg_vs_benchmark(panel, ranks, h, spy_fwd[h])
        return float(vs_spy[h][side].mean())

    rows = []
    for bucket, (main, robust) in BUCKET_HORIZONS.items():
        for side in SIDES:
            v = judge(leg(main)[side], main, regime, bar)
            rob = {str(h): {"mean": _finite(leg(h)[side].mean()),
                            "t": _finite(pass_t(leg(h)[side], h))} for h in robust}
            rows.append({
                "signal": sig.name, "family": sig.family, "column": sig.column,
                "orientation": sig.orientation, "bucket": bucket, "side": side,
                "horizon": main, "n_dates": v.n_dates, "mean": v.mean, "t": v.t,
                "periods": v.periods, "positive_periods": v.positive_periods,
                "up_mean": v.up_mean, "up_n": v.up_n, "down_mean": v.down_mean,
                "down_n": v.down_n, "robustness": json.dumps(rob, allow_nan=False), "passed": v.passed,
                "reasons": "; ".join(v.reasons), "mean_vs_spy": spy_mean(main, side)})
    return rows


def prune_redundant(results: pd.DataFrame, panel: pd.DataFrame, registry: Registry,
                    threshold: float = 0.8, sample_every: int = 5) -> pd.DataFrame:
    """Within each bucket/side, a passing signal correlated above `threshold` (oriented
    rank correlation) with a stronger passing signal is marked redundant."""
    out = results.copy()
    dates = sorted(panel["date"].unique())[::sample_every]
    sample = panel[panel["date"].isin(set(dates))]
    for (bucket, side), grp in out[out["passed"]].groupby(["bucket", "side"]):
        if len(grp) < 2:
            continue
        names = grp.sort_values("t", ascending=False)["signal"].tolist()
        oriented = pd.DataFrame({"date": sample["date"]})
        for n in names:
            s = registry.get(n)
            oriented[n] = s.orientation * sample[s.column].astype("float64")
        cache: dict[tuple[str, str], float | None] = {}

        def rho(a: str, b: str) -> float | None:
            key = (a, b) if a < b else (b, a)
            if key not in cache:
                c = factor_correlation(oriented, [a, b], min_names=50)
                cache[key] = None if c.empty else float(c.loc[a, b])
            return cache[key]

        kept: list[str] = []
        for n in names:
            dup = next(((k, r) for k in kept
                        if (r := rho(n, k)) is not None and r > threshold), None)
            if dup:
                i = out.index[(out["signal"] == n) & (out["bucket"] == bucket)
                              & (out["side"] == side)][0]
                out.at[i, "passed"] = False
                note = f"redundant with {dup[0]} (rho {dup[1]:.2f})"
                out.at[i, "reasons"] = "; ".join(x for x in (out.at[i, "reasons"], note) if x)
            else:
                kept.append(n)
    return out


def evaluate_all(panel: pd.DataFrame, registry: Registry, bar: PassBar = PassBar(),
                 progress=None, spy_fwd: pd.DataFrame | None = None) -> pd.DataFrame:
    regime = panel.groupby("date")["regime"].first()
    rows = []
    sigs = registry.all()
    for i, sig in enumerate(sigs, start=1):
        rows.extend(evaluate_signal(panel, sig, regime, bar, spy_fwd))
        if progress:
            progress(i, len(sigs), sig.name)
    results = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    return prune_redundant(results, panel, registry)
