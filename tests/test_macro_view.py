import numpy as np
import pandas as pd
import pytest
from barstore.macro import view as V


def _px(n=400, drift=0.001):
    ix = pd.bdate_range("2025-01-01", periods=n).strftime("%Y-%m-%d")
    up = 100 * np.exp(drift * np.arange(n))
    return pd.DataFrame({t: up for t in V.TICKERS}, index=ix)


def _series(px, **over):
    rows = []
    for k in V.SERIES_USED:
        v = over.get(k, 10.0)
        rows.append(pd.DataFrame({"series": k, "date": px.index, "value": v, "available": px.index, "source": "t"}))
    return pd.concat(rows)


def test_labels_sit_on_the_fixed_cuts():
    assert [V.label(x) for x in (0.26, 0.25, 0, -0.25, -0.26)] == ["risk-on", "mixed", "mixed", "mixed", "risk-off"]


def test_rising_markets_score_plus_one_and_falling_minus_one():
    for drift, want in ((0.001, 1.0), (-0.001, -1.0)):
        px = _px(drift=drift)
        out = V.assess(px, _series(px), pd.Series(0.5 + 100 * drift, index=px.index))
        g = {x["name"]: x["score"] for x in out["groups"]}
        assert g["US trend"] == want
        assert g["Global markets"] == pytest.approx(0.75 * want)       # copper vs gold is flat


def test_rising_yields_dollar_and_spreads_are_bad():
    px = _px()
    ramp = np.linspace(1, 9, len(px))
    out = V.assess(px, _series(px, UST10Y=ramp, DXY=ramp, BAA_SPREAD=ramp, VIX=30.0, VIX3M=20.0),
                   pd.Series(0.6, index=px.index))
    sign = {c["name"]: c["sign"] for g in out["groups"] for c in g["checks"]}
    for k in ("10-year yield, 3-month change", "Dollar index, 3 months", "Corporate credit spread, 3-month change",
              "VIX vs 3-month VIX", "VIX (under 20 is calm)"):
        assert sign[k] == -1, k


def test_a_figure_is_not_used_before_its_release():
    px = _px()
    s = _series(px)
    late = s["series"].eq("VIX") & s["date"].eq(px.index[-1])
    s.loc[late, ["value", "available"]] = [99.0, "2099-01-01"]
    c = {c["name"]: c for g in V.assess(px, s, pd.Series(0.6, index=px.index))["groups"] for c in g["checks"]}
    assert c["VIX (under 20 is calm)"]["value"] == "10.0"


def test_a_missing_series_is_named_and_left_out_of_the_score():
    px = _px()
    s = _series(px)
    out = V.assess(px, s[s["series"] != "MOVE"], pd.Series(0.6, index=px.index))
    assert out["missing"] == ["Bond volatility (MOVE) vs its one-year middle"]
    assert np.isfinite(out["score"])


def test_live_prices_add_one_row_and_keep_the_close_where_nothing_traded():
    px = _px()
    live = V.with_live(px, "2099-01-01", pd.Series({"SPY": 1.0, "NOPE": 5.0}))
    assert len(live) == len(px) + 1 and live["SPY"].iloc[-1] == 1.0 and live["QQQ"].iloc[-1] == px["QQQ"].iloc[-1]
    assert V.with_live(px, px.index[-1], pd.Series({"SPY": 1.0})) is px
    assert V.with_live(px, "2099-01-01", pd.Series(dtype=float)) is px
