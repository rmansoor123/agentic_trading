import numpy as np
import pandas as pd
import pytest

from barstore.flow import evaluate as E


def _panel(n_dates=40, n_names=100, signal=True, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    dates = pd.bdate_range("2020-01-01", periods=n_dates).strftime("%Y-%m-%d")
    for d in dates:
        m = rng.normal(size=n_names)
        f = (0.01 * m if signal else 0) + rng.normal(0, 0.001, n_names)
        rows.append(pd.DataFrame({"date": d, "ticker": [f"T{i}" for i in range(n_names)],
                                  "x": m, "w_fwd_5": f}))
    return pd.concat(rows, ignore_index=True)


def test_spread_positive_in_registered_direction_and_negative_when_flipped():
    p = _panel()
    s = E.date_series(p, "x", 1, [5])
    assert (s["spread_5"] > 0).all() and (s["ic_5"] > 0.9).all()
    s2 = E.date_series(p, "x", -1, [5])
    assert (s2["spread_5"] < 0).all()
    assert s["long_5"].mean() > 0 and s["short_5"].mean() > 0


def test_dates_with_too_few_names_are_skipped():
    p = _panel(n_names=E.MIN_NAMES - 1)
    assert E.date_series(p, "x", 1, [5]).empty


def test_non_overlap_t_uses_every_hth_date():
    s = pd.Series(np.r_[np.ones(50), -np.ones(50)] + 0.0,
                  index=pd.bdate_range("2020-01-01", periods=100).strftime("%Y-%m-%d"))
    s.iloc[::2] = 1.0
    # every 2nd observation is +1: mean 1, zero spread -> nan (no variance)
    assert np.isnan(E.non_overlap_t(s, 2))


def test_assess_needs_positive_train_and_reads_test_only():
    idx = pd.bdate_range("2015-01-01", periods=2000).strftime("%Y-%m-%d")
    rng = np.random.default_rng(0)
    s = pd.Series(0.01 + rng.normal(0, 0.002, len(idx)), index=idx)
    regime = pd.Series(np.where(np.arange(len(idx)) % 2, "up", "down"), index=idx)
    a = E.assess(s, 5, regime, train_end="2019-12-31")
    assert a["passed"] and a["test_n"] + a["train_n"] == len(idx)
    s2 = s.copy()
    s2[s2.index <= "2019-12-31"] *= -1                      # train negative, test positive
    b = E.assess(s2, 5, regime, train_end="2019-12-31")
    assert not b["passed"] and "train mean not positive" in b["reasons"]
