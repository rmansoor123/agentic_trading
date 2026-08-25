"""Purged walk-forward validation.

The purge tests are the ones that matter: without them the training set contains the
outcome of the test set, and every threshold looks better than it is.
"""
import pandas as pd
import pytest

from barstore.walkforward import (make_folds, purge_train, walk_forward,
                                  _neighbour_stability)


def _dates(n=800):
    return [f"d{i:04d}" for i in range(n)]


class TestMakeFolds:
    def test_produces_the_requested_number_of_folds(self):
        assert len(make_folds(_dates(), n_folds=5, min_train=252)) == 5

    def test_train_always_precedes_test(self):
        for tr_s, tr_e, te_s, te_e in make_folds(_dates(), min_train=252):
            assert tr_s < tr_e < te_s <= te_e

    def test_a_gap_separates_train_end_from_test_start(self):
        """Purge + embargo. Adjacent windows leak through overlapping labels."""
        folds = make_folds(_dates(), purge_days=21, embargo_days=5, min_train=252)
        for _, tr_e, te_s, _ in folds:
            gap = int(te_s[1:]) - int(tr_e[1:])
            assert gap >= 26, f"gap of {gap} days is smaller than purge+embargo"

    def test_windows_expand_rather_than_roll(self):
        folds = make_folds(_dates(), min_train=252)
        ends = [int(f[1][1:]) for f in folds]
        assert ends == sorted(ends) and all(f[0] == folds[0][0] for f in folds)

    def test_test_windows_do_not_overlap_each_other(self):
        folds = make_folds(_dates(), min_train=252)
        for a, b in zip(folds, folds[1:]):
            assert a[3] < b[2]

    def test_too_little_history_yields_no_folds(self):
        assert make_folds(_dates(100), min_train=252) == []


class TestPurge:
    def _panel(self, n=100):
        return pd.DataFrame({"date": _dates(n), "x": range(n)})

    def test_removes_rows_whose_label_window_reaches_the_test_period(self):
        p = self._panel()
        out = purge_train(p, train_end="d0099", test_start="d0125", purge_days=21)
        assert out["date"].max() == "d0078"      # 99 - 21

    def test_purging_shrinks_the_training_set(self):
        p = self._panel()
        assert len(purge_train(p, "d0099", "d0125", 21)) < len(p)

    def test_zero_purge_keeps_everything_up_to_train_end(self):
        p = self._panel()
        assert purge_train(p, "d0099", "d0125", 0)["date"].max() == "d0099"

    def test_unknown_train_end_does_not_raise(self):
        p = self._panel()
        assert len(purge_train(p, "not_a_date", "d0125", 21)) > 0


class TestNeighbourStability:
    def test_plateau_scores_near_zero(self):
        """Neighbours within a few percent of the optimum: a real parameter."""
        scored = [(1, 0.50), (2, 0.52), (3, 0.51)]
        assert abs(_neighbour_stability(scored, 1)) < 0.10

    def test_spike_scores_high(self):
        """The optimum stands alone — almost certainly noise."""
        scored = [(1, 0.10), (2, 0.90), (3, 0.10)]
        assert _neighbour_stability(scored, 1) > 0.8

    def test_a_flat_sweep_is_not_mistaken_for_a_spike(self):
        """Normalising by the sweep's spread made this read 0.75 — a false spike."""
        assert abs(_neighbour_stability([(1, 0.500), (2, 0.502), (3, 0.501)], 1)) < 0.05

    def test_flat_scores_return_zero(self):
        assert _neighbour_stability([(1, 0.5), (2, 0.5), (3, 0.5)], 1) == 0.0


def _leaky_panel(n=800):
    """A panel where the label is a deterministic function of a FUTURE-only fact.

    `signal` is noise. `label` depends on the date index alone, so any apparent skill
    is leakage rather than prediction.
    """
    rows = []
    for i, d in enumerate(_dates(n)):
        rows.append({"date": d, "signal": (i * 37) % 100,
                     "label": 1.0 if (i // 50) % 2 == 0 else -1.0})
    return pd.DataFrame(rows)


class TestWalkForward:
    def _score(self, s):
        return float(s["label"].mean()) if len(s) else None

    def test_reports_one_result_per_fold(self):
        p = _leaky_panel()
        res = walk_forward(p, p["signal"] >= 0, "signal", [20, 50, 80], "le",
                           self._score, n_folds=4, min_train=252)
        assert res.n_folds == 4

    def test_each_fold_records_train_and_test_scores_separately(self):
        p = _leaky_panel()
        res = walk_forward(p, p["signal"] >= 0, "signal", [20, 50, 80], "le",
                           self._score, n_folds=3, min_train=252)
        for f in res.folds:
            assert f.chosen is not None and f.train_score is not None

    def test_out_of_sample_summary_uses_test_scores_only(self):
        p = _leaky_panel()
        res = walk_forward(p, p["signal"] >= 0, "signal", [20, 50, 80], "le",
                           self._score, n_folds=3, min_train=252)
        oos = [f.test_score for f in res.folds if f.test_score is not None]
        assert res.oos_mean == pytest.approx(sum(oos) / len(oos))

    def test_a_pure_noise_signal_does_not_survive_out_of_sample(self):
        """In-sample the best of several thresholds always looks positive; the test
        window is what exposes it."""
        p = _leaky_panel()
        res = walk_forward(p, p["signal"] >= 0, "signal", [10, 20, 40, 60, 80, 99], "le",
                           self._score, n_folds=5, min_train=252)
        in_sample = [f.train_score for f in res.folds if f.train_score is not None]
        assert all(v >= 0 for v in in_sample), "sweep should look good in-sample"
        assert res.oos_positive_folds < res.n_folds, \
            "noise must not be positive in every out-of-sample fold"

    def test_chosen_thresholds_are_tracked_for_stability(self):
        p = _leaky_panel()
        res = walk_forward(p, p["signal"] >= 0, "signal", [20, 50, 80], "le",
                           self._score, n_folds=4, min_train=252)
        assert len(res.chosen_values) == res.n_folds

    def test_insufficient_history_returns_no_folds(self):
        p = _leaky_panel(100)
        res = walk_forward(p, p["signal"] >= 0, "signal", [50], "le",
                           self._score, min_train=252)
        assert res.n_folds == 0 and res.oos_mean is None
