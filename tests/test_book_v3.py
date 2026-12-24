import numpy as np
import pandas as pd
import pytest

import run_book_v3 as v3

B, R = "v3_beat:sector_neutral", "current:sector_neutral"


def _m(b_train=1.5, b_test=2.0, r_train=1.4, r_test=1.9, passed=True):
    rows = [(B, "train", b_train, True), (B, "test", b_test, passed),
            (R, "train", r_train, True), (R, "test", r_test, True)]
    return pd.DataFrame([{"book": b, "period": p, "sharpe": s, "passed": ok,
                          "reasons": "" if ok else "x"} for b, p, s, ok in rows])


def test_promoted_only_when_every_condition_holds():
    assert v3.verdict(True, _m(), 2.5, B, R) == []
    assert v3.verdict(False, _m(), 2.5, B, R)
    assert v3.verdict(True, _m(passed=False), 2.5, B, R)
    assert v3.verdict(True, _m(b_train=1.3), 2.5, B, R)
    assert v3.verdict(True, _m(b_test=1.8), 2.5, B, R)
    assert v3.verdict(True, _m(b_train=0.9, r_train=0.8), 2.5, B, R)
    assert v3.verdict(True, _m(), 1.9, B, R)
    assert v3.verdict(True, _m(), float("nan"), B, R)


def test_compare_splits_the_difference_by_period():
    idx = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2021-10-01", periods=130)]
    rng = np.random.default_rng(0)
    b = pd.DataFrame({"total": rng.normal(0, 0.01, 130)}, index=idx)
    test = np.array([d >= "2022-01-01" for d in idx])
    a = b + np.where(test, 0.0003, 0.0001)[:, None]
    c = v3.compare(a, b)
    assert c["diff_train_bps"] == pytest.approx(1.0) and c["diff_test_bps"] == pytest.approx(3.0)
    assert c["diff_t"] > 2


def test_only_the_long_side_gets_new_signals_and_they_share_the_earnings_group():
    assert v3.LONG_EXTRAS["current"] == []
    assert {c.family for x in v3.LONG_EXTRAS.values() for c in x} == {"earnings"}
