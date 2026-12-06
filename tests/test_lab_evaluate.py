# tests/test_lab_evaluate.py
import json

import numpy as np
import pandas as pd

from barstore.lab.evaluate import RESULT_COLUMNS, evaluate_all, prune_redundant
from barstore.lab.registry import ALL_HORIZONS, Registry, Signal


def _panel(n_dates=700, n_names=60, seed=5):
    """Signal A and its near-copy A2 predict the next return; B independently does too;
    N is noise. Every horizon column carries the same next-period return."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2016-01-01", periods=n_dates).strftime("%Y-%m-%d")
    frames = []
    for i, d in enumerate(dates):
        a = rng.normal(size=n_names)
        b = rng.normal(size=n_names)
        fwd = 0.004 * a + 0.004 * b + rng.normal(0, 0.01, n_names)
        frames.append(pd.DataFrame({
            "date": d, "ticker": [f"T{k}" for k in range(n_names)],
            "a": a, "a2": a + rng.normal(0, 0.05, n_names), "b": b,
            "noise": rng.normal(size=n_names), "fwd": fwd,
            "regime": "up" if i % 2 == 0 else "down"}))
    p = pd.concat(frames, ignore_index=True)
    for h in ALL_HORIZONS:
        p[f"w_fwd_{h}"] = p["fwd"]
        p[f"mkt_{h}"] = p.groupby("date")["fwd"].transform("mean")
    return p


def _registry():
    r = Registry()
    for name, col in (("A", "a"), ("A2", "a2"), ("B", "b"), ("N", "noise")):
        r.register(Signal(name=name, family="price_volume", orientation=1, column=col,
                          rationale="test"))
    return r


def test_evaluate_all_returns_one_row_per_signal_bucket_side():
    res = evaluate_all(_panel(), _registry())
    assert list(res.columns) == RESULT_COLUMNS
    assert len(res) == 4 * 6 * 2
    row = res[(res["signal"] == "B") & (res["bucket"] == 2) & (res["side"] == "long")].iloc[0]
    assert row["horizon"] == 2 and row["passed"]
    rob = json.loads(row["robustness"])
    assert set(rob) == {"1", "3"} and rob["1"]["t"] > 3


def test_noise_fails_and_long_horizons_fail_for_lack_of_history():
    res = evaluate_all(_panel(), _registry())
    noise = res[(res["signal"] == "N") & (res["bucket"] == 2)]
    assert not noise["passed"].any()
    b7 = res[(res["signal"] == "B") & (res["bucket"] == 7)]
    assert not b7["passed"].any() and b7["reasons"].str.contains("history").all()


def test_near_duplicate_is_pruned_keeping_the_stronger():
    res = evaluate_all(_panel(), _registry())
    b2 = res[(res["bucket"] == 2) & (res["side"] == "long")].set_index("signal")
    passed = set(b2.index[b2["passed"]])
    assert "B" in passed
    assert len(passed & {"A", "A2"}) == 1
    loser = ({"A", "A2"} - passed).pop()
    assert "redundant with" in b2.loc[loser, "reasons"]


def test_prune_redundant_is_a_no_op_with_one_passer():
    res = pd.DataFrame([{**{c: None for c in RESULT_COLUMNS}, "signal": "A", "bucket": 2,
                         "side": "long", "passed": True, "t": 5.0, "reasons": ""}])
    out = prune_redundant(res, _panel(n_dates=40), _registry())
    assert out["passed"].tolist() == [True]
