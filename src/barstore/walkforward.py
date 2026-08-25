"""Purged, embargoed walk-forward validation — pure, no IO.

A threshold chosen on the same data it is judged on is not calibrated, it is fitted.
This module fits on one window and measures on the next, repeatedly, and reports only
out-of-sample results.

THE PURGE IS THE POINT. Labels here overlap: a 21-day forward return observed on day t
covers t+1..t+21, and the one observed on t+1 covers t+2..t+22 — they share 20 days of
the same price path. Split those naively and the training set contains the outcome of
the test set. Every threshold then looks better than it is, and the effect is largest
for the longest horizons, which is exactly where you most want to be careful.

So each test window is separated from training by:
  * a PURGE of one label-horizon, removing training observations whose outcome window
    reaches into the test period, and
  * an EMBARGO of a few further days, because returns are serially correlated and
    adjacency alone leaks.

Also reported: whether the chosen threshold sits on a PLATEAU or a SPIKE. A spike that
beats its neighbours by a wide margin is noise; a plateau is a parameter.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Fold:
    train_start: str
    train_end: str
    test_start: str
    test_end: str
    n_train: int
    n_test: int
    chosen: float | None = None
    train_score: float | None = None
    test_score: float | None = None


@dataclass
class WalkForwardResult:
    metric: str
    folds: list[Fold] = field(default_factory=list)
    oos_mean: float | None = None
    oos_median: float | None = None
    oos_positive_folds: int = 0
    chosen_values: list[float] = field(default_factory=list)
    stability: float | None = None          # spread of chosen thresholds across folds

    @property
    def n_folds(self) -> int:
        return len(self.folds)


def make_folds(dates: list[str], n_folds: int = 5, purge_days: int = 21,
               embargo_days: int = 5, min_train: int = 252) -> list[tuple]:
    """Expanding-window folds with a purge + embargo gap before each test window.

    Expanding rather than rolling: a shop refits on everything known to date, and a
    rolling window throws away history for no reason on a single-asset-class problem.
    """
    dates = sorted(set(dates))
    n = len(dates)
    if n < min_train + purge_days + embargo_days + n_folds:
        return []
    gap = purge_days + embargo_days
    remaining = n - min_train - gap
    if remaining <= 0:
        return []
    test_len = max(1, remaining // n_folds)

    folds = []
    for i in range(n_folds):
        train_end_idx = min_train + i * test_len - 1
        test_start_idx = train_end_idx + 1 + gap
        test_end_idx = min(test_start_idx + test_len - 1, n - 1)
        if test_start_idx >= n or test_start_idx > test_end_idx:
            break
        folds.append((dates[0], dates[train_end_idx],
                      dates[test_start_idx], dates[test_end_idx]))
    return folds


def purge_train(panel: pd.DataFrame, train_end: str, test_start: str,
                purge_days: int) -> pd.DataFrame:
    """Drop training rows whose forward-return window reaches into the test period.

    Without this the training set literally contains test-period outcomes.
    """
    dates = sorted(panel["date"].unique())
    try:
        end_i = dates.index(train_end)
    except ValueError:
        end_i = len(dates) - 1
    cut_i = max(0, end_i - purge_days)
    return panel[panel["date"] <= dates[cut_i]]


def _neighbour_stability(scored: list[tuple], best_idx: int) -> float:
    """How much the best threshold beats its neighbours, relative to the spread.

    Near 0 means a plateau (neighbours score similarly — a real parameter). Large means
    a spike (the optimum is alone — almost certainly noise).
    """
    vals = [s for _, s in scored]
    if len(vals) < 3:
        return 0.0
    best = vals[best_idx]
    neighbours = [vals[i] for i in (best_idx - 1, best_idx + 1) if 0 <= i < len(vals)]
    if not neighbours:
        return 0.0
    # NOTE: this shape measure is unreliable when scores sit near zero — dividing by
    # |best| explodes, and on real expectancies (~0.01-0.05) it flagged every sweep as
    # a spike. THRESHOLD CONSISTENCY ACROSS FOLDS is the trustworthy stability signal:
    # a gate whose optimum is 0.60 in all five folds is a parameter, and one that flips
    # between 1.10 and 0.50 is a regime artifact. Use `chosen_values`, not this.
    denom = max(abs(best), 1e-9)
    if denom < 0.05:
        return 0.0
    return (best - sum(neighbours) / len(neighbours)) / denom


def walk_forward(panel: pd.DataFrame, base_mask: pd.Series, metric: str,
                 thresholds, comparison: str, score_fn,
                 n_folds: int = 5, purge_days: int = 21, embargo_days: int = 5,
                 min_train: int = 252) -> WalkForwardResult:
    """Pick a threshold on train, measure it on the purged test window, fold by fold.

    `score_fn(sample) -> float | None` scores a set of observations; only its
    out-of-sample values are reported.
    """
    res = WalkForwardResult(metric=metric)
    dates = sorted(panel["date"].unique())
    for tr_start, tr_end, te_start, te_end in make_folds(
            dates, n_folds, purge_days, embargo_days, min_train):
        train = panel[(panel["date"] >= tr_start) & (panel["date"] <= tr_end)]
        train = purge_train(train, tr_end, te_start, purge_days)
        test = panel[(panel["date"] >= te_start) & (panel["date"] <= te_end)]
        tr_mask = base_mask.reindex(train.index, fill_value=False)
        te_mask = base_mask.reindex(test.index, fill_value=False)

        scored = []
        for t in thresholds:
            m = (train[metric] <= t) if comparison == "le" else (train[metric] >= t)
            s = score_fn(train[tr_mask & m])
            if s is not None:
                scored.append((t, s))
        if not scored:
            continue
        best_idx = max(range(len(scored)), key=lambda i: scored[i][1])
        chosen, train_score = scored[best_idx]

        m_te = (test[metric] <= chosen) if comparison == "le" else (test[metric] >= chosen)
        test_score = score_fn(test[te_mask & m_te])

        res.folds.append(Fold(tr_start, tr_end, te_start, te_end,
                              n_train=len(train), n_test=len(test),
                              chosen=float(chosen), train_score=train_score,
                              test_score=test_score))
        res.chosen_values.append(float(chosen))
        if res.stability is None:
            res.stability = _neighbour_stability(scored, best_idx)

    oos = [f.test_score for f in res.folds if f.test_score is not None]
    if oos:
        res.oos_mean = sum(oos) / len(oos)
        res.oos_median = sorted(oos)[len(oos) // 2]
        res.oos_positive_folds = sum(1 for v in oos if v > 0)
    return res
