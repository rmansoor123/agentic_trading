import numpy as np
import pandas as pd
import pytest

from barstore.macro import lab as ml
from barstore.macro import series as s


def _dates(n, start="1999-01-01"):
    return pd.bdate_range(start, periods=n).strftime("%Y-%m-%d")


def test_zscore_uses_only_the_past():
    x = pd.Series(np.random.default_rng(0).normal(size=1200))
    z1 = ml.zscore(x)
    x2 = x.copy()
    x2.iloc[1000:] = 50.0
    z2 = ml.zscore(x2)
    pd.testing.assert_series_equal(z1.iloc[:1000], z2.iloc[:1000])
    assert z1.iloc[:251].isna().all() and z1.iloc[300:].abs().max() <= ml.Z_CLIP


def test_macro_inputs_are_point_in_time():
    d = _dates(400)
    spy = pd.Series(np.linspace(100, 140, 400), index=d)
    vix = s.stamp(s.SERIES["VIX"], pd.DataFrame({"date": d, "value": np.arange(400.0)}), "x")
    out = ml.macro_inputs(d, spy, None, vix)
    # VIX dated d[k] is usable from d[k+1]
    assert out["vix_level"].iloc[10] == 9.0
    assert out["vix_change"].iloc[300] == pytest.approx(21.0)
    assert out["trend"].iloc[:199].isna().all()


def test_index_forward_enters_next_open():
    b = pd.DataFrame({"date": _dates(5), "open": [10, 11, 12, 13, 14.0],
                      "close": [10.5, 11.5, 12.5, 13.5, 14.5]})
    f = ml.index_forward(b, horizons=(2,))
    assert f[2].iloc[0] == pytest.approx(12.5 / 11 - 1)


def _fake(n=8200, signal_strength=0.0, seed=1):
    rng = np.random.default_rng(seed)
    d = _dates(n, "1995-01-02")
    z = pd.Series(rng.normal(size=n), index=d)
    fwd = pd.Series(signal_strength * z + rng.normal(0, 0.02, n), index=d)
    return d, z, fwd


def test_a_real_timing_signal_scores_and_noise_does_not():
    d, z, fwd = _fake(signal_strength=0.01)
    zz = pd.DataFrame({"trend": z})
    F = {"SPY": pd.DataFrame({5: fwd, 21: fwd, 63: fwd})}
    regime = pd.Series("up", index=d)
    res = ml.evaluate_inputs(zz, F, regime)
    r = res[(res.horizon == 5)].iloc[0]
    assert r.t_train > 3 and r.t_test > 3
    d, z, fwd = _fake(signal_strength=0.0, seed=2)
    res = ml.evaluate_inputs(pd.DataFrame({"trend": z}),
                             {"SPY": pd.DataFrame({5: fwd, 21: fwd, 63: fwd})}, regime)
    assert abs(res[res.horizon == 5].iloc[0].t_train) < 3


def test_composite_selects_on_train_only_and_labels():
    d = _dates(10)
    z = pd.DataFrame({"trend": np.linspace(-1, 1, 10), "vix_change": np.zeros(10)}, index=d)
    res = pd.DataFrame({"input": ["trend", "vix_change"], "target": "SPY", "horizon": 21,
                        "t_train": [2.5, 1.0]})
    comp, sel = ml.composite(z, res)
    assert sel == ["trend"]
    assert comp.tolist() == z["trend"].tolist()
    lab = ml.label(comp)
    assert lab.iloc[0] == "risk-off" and lab.iloc[-1] == "risk-on" and lab.iloc[5] == "neutral"


def test_regime_odds_counts_test_period_only():
    d = _dates(6, "2015-12-28")
    labels = pd.Series(["risk-on"] * 6, index=d)
    f = pd.DataFrame({h: [0.01, -0.01, 0.02, 0.03, -0.02, 0.01] for h in ml.HORIZONS}, index=d)
    o = ml.regime_odds(labels, f)
    r = o[(o.horizon == 5) & (o.regime == "risk-on")].iloc[0]
    test_n = int((pd.Index(d) >= ml.TEST_START).sum())
    assert r.n == test_n


def test_dollar_prefers_the_long_series_when_broad_dollar_starts_late():
    d = _dates(10)
    ser = pd.concat([
        s.stamp(s.SERIES["DOLLAR"], pd.DataFrame({"date": ["2006-01-02"], "value": [100.0]}), "fred"),
        s.stamp(s.SERIES["DXY"], pd.DataFrame({"date": d, "value": np.arange(10.0) + 90}), "eodhd"),
    ])
    v = ml.dollar_series(ser, d)
    assert v.iloc[-1] == 98.0


def test_credit_uses_baa_when_high_yield_history_is_short_never_a_splice():
    d = _dates(10, start="1999-12-27")      # high-yield starts after the train start
    ser = pd.concat([
        s.stamp(s.SERIES["HY_OAS"], pd.DataFrame({"date": d[-2:], "value": [3.5, 3.6]}), "fred"),
        s.stamp(s.SERIES["BAA_SPREAD"], pd.DataFrame({"date": d, "value": np.arange(10.0) / 10 + 1}), "fred"),
    ])
    v = ml.credit_series(ser, d)
    assert v.iloc[-1] == pytest.approx(1.8)
    assert v.max() < 2


def test_industry_panel_momentum_and_forward_returns():
    d = _dates(300)
    rows = []
    for gname, r in (("A", 0.002), ("B", 0.0)):
        idx = np.cumprod(np.full(300, 1 + r))
        rows.append(pd.DataFrame({"level": "industry", "group": gname, "date": d, "n": 10,
                                  "ret_ew": r, "index_ew": idx, "breadth_50": 0.5}))
    p = ml.industry_panel(pd.concat(rows, ignore_index=True), None, horizons=(5,))
    a = p[p.ticker == "A"].reset_index(drop=True)
    assert a["ind_mom_3_1"].iloc[100] == pytest.approx(1.002 ** 42 - 1, rel=1e-9)
    assert a["fwd_5d"].iloc[100] == pytest.approx(1.002 ** 5 - 1, rel=1e-9)
    assert a["ind_mom_12_1"].iloc[:252].isna().all()
