import numpy as np
import pandas as pd
import pytest

from barstore.lab.legs import leg_series, signal_ranks


def _panel(n_dates=3, n_names=50, seed=0, predictive=True):
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(n_dates):
        sig = rng.normal(size=n_names)
        fwd = (0.01 * sig if predictive else 0) + rng.normal(0, 0.001, n_names)
        for i in range(n_names):
            rows.append({"date": f"2024-01-{d + 1:02d}", "ticker": f"T{i}",
                         "sig": sig[i], "w_fwd_1": fwd[i]})
    p = pd.DataFrame(rows)
    p["mkt_1"] = p.groupby("date")["w_fwd_1"].transform("mean")
    return p


def test_predictive_signal_wins_on_both_legs():
    p = _panel()
    legs = leg_series(p, signal_ranks(p, "sig", 1), horizon=1)
    assert (legs["long"] > 0).all() and (legs["short"] > 0).all()
    assert len(legs) == 3


def test_wrong_orientation_loses_on_both_legs():
    p = _panel()
    legs = leg_series(p, signal_ranks(p, "sig", -1), horizon=1)
    assert (legs["long"] < 0).all() and (legs["short"] < 0).all()


def test_leg_is_top_fifth_minus_universe_mean():
    p = _panel(n_dates=1)
    ranks = signal_ranks(p, "sig", 1)
    legs = leg_series(p, ranks, horizon=1)
    top = p[ranks > 0.8]
    assert legs["long"].iloc[0] == pytest.approx(top["w_fwd_1"].mean() - p["w_fwd_1"].mean())


def test_thin_dates_are_skipped_and_ranks_ignore_missing_forward_returns():
    p = _panel(n_dates=2)
    p.loc[(p["date"] == "2024-01-02") & (p.index % 50 >= 10), "sig"] = np.nan   # 10 names left
    ranks = signal_ranks(p, "sig", 1, min_names=20)
    assert ranks[p["date"] == "2024-01-02"].isna().all()
    # a missing forward return does not change anyone's rank
    p2 = p.copy()
    p2.loc[0, "w_fwd_1"] = np.nan
    assert signal_ranks(p2, "sig", 1).equals(ranks)
    assert list(leg_series(p, ranks, horizon=1).index) == ["2024-01-01"]
