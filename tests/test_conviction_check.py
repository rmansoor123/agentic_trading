import json

import numpy as np
import pandas as pd
import pytest

from barstore import conviction as cv
from barstore.lab import conviction_check as C
from barstore.lab.registry import Signal

SIGS = [Signal("a", "price_volume", 1, "x", ""), Signal("e", "earnings", 1, "eps_surprise", "")]


def _panel(dates=2, names=200, seed=0):
    r = np.random.default_rng(seed)
    n = dates * names
    return pd.DataFrame({
        "date": np.repeat(pd.bdate_range("2024-03-01", periods=dates).strftime("%Y-%m-%d"), names),
        "ticker": np.tile([f"T{i}" for i in range(names)], dates), "x": r.normal(size=n),
        "eps_surprise": r.normal(size=n), "days_since_report": r.integers(1, 90, n).astype(float),
        "insider_buyers_30": r.integers(0, 2, n).astype(float), "atr_pct": r.uniform(0.004, 0.05, n),
        "log_dollar_volume": np.log(r.uniform(1e6, 6e7, n)), "sector": r.choice(list("ABCDEFGHIJ"), n),
        "w_fwd_2": r.normal(size=n)})


@pytest.mark.parametrize("side", ["long", "short"])
def test_points_match_the_original_formula(side):   # still live for setup leads
    p = _panel(dates=1)
    ahead = pd.Series(np.arange(len(p)) % 5 == 0, index=p.index)
    score = C.side_score(p, SIGS, side)
    t = C.traits(p, SIGS, side, ahead)
    dv = np.exp(p["log_dollar_volume"])
    got = C.points(t, score, dv)
    pct = {s.name: p[s.column].rank(pct=True) for s in SIGS}
    leads = pd.DataFrame({
        "ticker": p["ticker"], "side": side, "bucket": 2, "source": "legacy", "setup": f"lab_{side}",
        "strength": score, "risk_atr": 1.0, "atr_pct": p["atr_pct"], "dollar_volume": dv, "hold_bars": 2,
        "signals": [json.dumps([{"signal": s.name, "family": s.family, "percentile": float(pct[s.name][i])}
                                for s in SIGS]) for i in p.index]})
    day = pd.Timestamp(p["date"].iloc[0])
    ctx = cv.Context(as_of=p["date"].iloc[0], insider_buyers=set(p.loc[p["insider_buyers_30"] > 0, "ticker"]),
                     earnings_last={k: ((day - pd.Timedelta(days=int(d))).strftime("%Y-%m-%d"), s) for k, d, s in
                                    zip(p["ticker"], p["days_since_report"], p["eps_surprise"])},
                     earnings_next={k: (day + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                                    for k in p.loc[ahead, "ticker"]})
    parts = pd.DataFrame([json.loads(x) for x in cv.score(leads, ctx)["conviction_parts"]], index=p.index)
    want = parts[["strength", "agreement", "conflicts"]].sum(axis=1) + parts["fit"] - 5      # stop 3 + regime 2
    assert np.abs(got - want).max() < 0.051                                                 # parts are rounded


def test_report_within_holding_period():
    p = pd.DataFrame({"ticker": ["A", "A", "A", "B"], "date": ["2024-03-01", "2024-03-05", "2024-03-06", "2024-03-05"]})
    e = pd.DataFrame({"ticker": ["A"], "report_date": ["2024-03-06"]})
    assert C.report_within(p, e, 2).tolist() == [False, True, False, False]


def test_split_diff_needs_names_on_both_sides():
    ret = pd.Series(np.r_[np.full(6, 0.02), np.full(6, 0.01), np.full(12, 0.5)])
    date = pd.Series(["d1"] * 12 + ["d2"] * 12)
    fav = pd.Series([1.0] * 6 + [0.0] * 6 + [1.0] * 9 + [0.0] * 3)
    assert C.split_diff(ret, date, fav).to_dict() == {"d1": pytest.approx(0.01)}


def test_series_are_signed_for_the_side_and_the_day_type_slope_is_the_mean_gap():
    p = _panel(dates=3)
    p["w_fwd_2"] = -0.02
    s = C.list_series(p, SIGS, "short", 2, pd.Series(False, index=p.index))
    assert s["level"].tolist() == pytest.approx([0.01] * 3) and s["whole"].abs().max() < 1e-12
    r = np.random.default_rng(0)
    x = pd.Series(r.integers(0, 2, 800).astype(float))
    v = C.day_type_verdict(0.001 * x + pd.Series(r.normal(scale=0.001, size=800)), x, 2)
    assert v["verdict"] == "supported" and v["bp_per_day"] == pytest.approx(v["favoured_bp"] - v["other_bp"])
