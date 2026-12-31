import numpy as np
import pandas as pd

from barstore.system import regime as R

DAYS = pd.bdate_range("2025-06-02", periods=400).strftime("%Y-%m-%d")


def inputs(slope, vix):
    c = pd.Series(100 * (1 + slope) ** np.arange(400), index=DAYS)
    spy = pd.DataFrame({"high": c * 1.004, "low": c * 0.996, "close": c})
    s = pd.concat([pd.DataFrame({"series": k, "date": DAYS, "available": DAYS, "value": v}) for k, v in
                   {"VIX": np.r_[np.linspace(15, 20, 399), vix], "VIX3M": np.full(400, 21.0), "BAA_SPREAD": np.linspace(1, 3, 400), "UST2Y": np.full(400, 4.0), "GEX": np.linspace(9, 1, 400)}.items()])
    b = pd.DataFrame({"date": DAYS, "pct_above_50": np.linspace(0.2, 0.9, 400)})
    rng = np.random.default_rng(0); common = rng.normal(0, 0.01, (63, 1))
    return spy, s, b, pd.DataFrame(common + rng.normal(0, 0.01, (63, 40)))


def test_a_rising_calm_market_and_a_falling_wild_one():
    spy, s, b, d = inputs(0.001, 10.0)
    r = R.states(spy, s, b, d, [], DAYS[-1]); x = {k["name"]: k["state"] for k in r["dimensions"]}
    assert tuple(x) == R.DIMENSIONS and r["tags"] == ["any", "up", "quiet"]
    assert x["Direction"] == "Rising" and x["Trend strength"] == "Strong" and x["Volatility"] == "Low" and x["Stress"] == "Calm" and x["Credit"] == "Worsening"
    assert x["Interest rates"] == "Stable" and x["Dealer hedging"] == "Feeds moves" and x["Moving together"] == "High" and x["Financial conditions"] == "Not known"
    spy, s, b, d = inputs(-0.001, 40.0)
    r = R.states(spy, s, b, d, [], DAYS[-1]); x = {k["name"]: k["state"] for k in r["dimensions"]}
    assert x["Direction"] == "Falling" and x["Volatility"] == "Extreme" and x["Stress"] == "Stressed" and "wild" in r["tags"] and "down" in r["tags"]


def test_only_what_was_known_that_day():
    spy, s, b, d = inputs(0.001, 10.0)
    s.loc[(s["series"] == "VIX") & (s["date"] == DAYS[-1]), "available"] = "2099-01-01"
    assert "VIX 20.0" in next(x["reading"] for x in R.states(spy, s, b, d, [], DAYS[-1])["dimensions"] if x["name"] == "Volatility")
    old = s[(s["series"] != "VIX") | (s["date"] < DAYS[-60])]
    assert next(x["state"] for x in R.states(spy, old, b, d, [], DAYS[-1])["dimensions"] if x["name"] == "Volatility") == "Not known"
