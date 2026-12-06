import numpy as np
import pandas as pd
import pytest

from barstore.lab.legs import leg_series, leg_vs_benchmark, signal_ranks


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


def test_leg_is_top_fifth_minus_the_ranked_set_mean():
    p = _panel(n_dates=1)
    p.loc[p.index[:5], "sig"] = np.nan          # five names the signal cannot see
    ranks = signal_ranks(p, "sig", 1)
    legs = leg_series(p, ranks, horizon=1)
    ranked = p[ranks.notna()]
    top = p[ranks > 0.8]
    bottom = p[ranks <= 0.2]
    bench = ranked["w_fwd_1"].mean()
    assert legs["long"].iloc[0] == pytest.approx(top["w_fwd_1"].mean() - bench)
    assert legs["short"].iloc[0] == pytest.approx(bench - bottom["w_fwd_1"].mean())


def test_benchmark_excludes_names_without_a_signal_value_or_forward_return():
    p = _panel(n_dates=2, predictive=False)
    # young listings: no signal value yet, and a huge forward return that a
    # whole-universe benchmark would absorb
    young = p["ticker"].isin(["T0", "T1", "T2", "T3", "T4"])
    p.loc[young, "sig"] = np.nan
    p.loc[young, "w_fwd_1"] = 0.50
    p.loc[p["ticker"] == "T10", "w_fwd_1"] = np.nan     # ranked, but no forward return
    p["mkt_1"] = p.groupby("date")["w_fwd_1"].transform("mean")
    ranks = signal_ranks(p, "sig", 1)
    legs = leg_series(p, ranks, horizon=1)
    for d, grp in p.groupby("date"):
        r = ranks[grp.index]
        ok = r.notna() & grp["w_fwd_1"].notna()
        bench = grp.loc[ok, "w_fwd_1"].mean()
        top = grp.loc[ok & (r > 0.8), "w_fwd_1"].mean()
        assert legs.loc[d, "long"] == pytest.approx(top - bench)
        assert abs(legs.loc[d, "long"]) < 0.01            # not dragged down by the 50%s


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


def test_leg_vs_benchmark_is_leg_mean_minus_spy_with_the_short_side_flipped():
    p = _panel(n_dates=3)
    p.loc[p.index[:5], "sig"] = np.nan
    ranks = signal_ranks(p, "sig", 1)
    spy = pd.Series([0.01, -0.02, 0.005], index=["2024-01-01", "2024-01-02", "2024-01-03"])
    vs = leg_vs_benchmark(p, ranks, 1, spy)
    for d, grp in p.groupby("date"):
        r = ranks[grp.index]
        top = grp.loc[r > 0.8, "w_fwd_1"].mean()
        bottom = grp.loc[r <= 0.2, "w_fwd_1"].mean()
        assert vs.loc[d, "long"] == pytest.approx(top - spy[d])
        assert vs.loc[d, "short"] == pytest.approx(spy[d] - bottom)
    # a date SPY has no forward return for gives NaN, not a borrowed value
    vs = leg_vs_benchmark(p, ranks, 1, spy.iloc[:2])
    assert np.isnan(vs.loc["2024-01-03", "long"])
