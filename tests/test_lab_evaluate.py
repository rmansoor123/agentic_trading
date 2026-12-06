# tests/test_lab_evaluate.py
import json

import numpy as np
import pytest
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


def _strict(s):
    def boom(c):
        raise ValueError(c)
    return json.loads(s, parse_constant=boom)


def test_sparse_passer_does_not_disable_pruning():
    p = _panel()
    p["sparse"] = p["b"].where(p["ticker"].str[1:].astype(int) < 30)  # NaN on half the rows
    r = _registry()
    r.register(Signal(name="S", family="price_volume", orientation=1, column="sparse",
                      rationale="test"))
    res = evaluate_all(p, r)
    b2 = res[(res["bucket"] == 2) & (res["side"] == "long")].set_index("signal")
    assert b2.loc["S", "passed"] or "redundant with" in b2.loc["S", "reasons"]  # S was a passer
    passed = set(b2.index[b2["passed"]])
    assert len(passed & {"A", "A2"}) == 1


def test_robustness_json_is_strict_with_none_for_missing():
    p = _panel()
    p["w_fwd_180"] = np.nan  # a robustness horizon with no data at all
    res = evaluate_all(p, _registry())
    seen_none = False
    for s in res["robustness"]:
        rob = _strict(s)
        assert "NaN" not in s
        for v in rob.values():
            seen_none |= v["mean"] is None or v["t"] is None
    assert seen_none


def test_robustness_t_uses_the_same_sized_newey_west_as_the_verdict():
    from barstore.lab.legs import leg_series, signal_ranks
    from barstore.lab.verdict import pass_t
    p = _panel()
    res = evaluate_all(p, _registry())
    row = res[(res["signal"] == "B") & (res["bucket"] == 4) & (res["side"] == "long")].iloc[0]
    legs = leg_series(p, signal_ranks(p, "b", 1), 10)
    assert json.loads(row["robustness"])["10"]["t"] == pytest.approx(pass_t(legs["long"], 10))


def test_mean_vs_spy_is_the_leg_mean_against_spy_over_the_same_window():
    from barstore.lab.legs import leg_vs_benchmark, signal_ranks
    p = _panel()
    dates = sorted(p["date"].unique())
    spy = pd.DataFrame({h: np.linspace(-0.01, 0.01, len(dates)) for h in ALL_HORIZONS},
                       index=dates)
    res = evaluate_all(p, _registry(), spy_fwd=spy)
    ranks = signal_ranks(p, "b", 1)
    for side in ("long", "short"):
        row = res[(res["signal"] == "B") & (res["bucket"] == 3) & (res["side"] == side)].iloc[0]
        vs = leg_vs_benchmark(p, ranks, 5, spy[5])
        assert row["mean_vs_spy"] == pytest.approx(vs[side].mean())
    assert evaluate_all(p, _registry())["mean_vs_spy"].isna().all()   # no SPY given
