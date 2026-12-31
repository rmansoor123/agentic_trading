import numpy as np
import pandas as pd

from barstore import trend
from barstore.system.growth import growth

DAYS = pd.bdate_range("2024-01-01", periods=420).strftime("%Y-%m-%d")


def frame():
    n, rng = np.arange(420), np.random.default_rng(1)
    noise = np.exp(np.cumsum(rng.normal(0, 0.004, 420) - 0) * 0.2)
    c = pd.DataFrame({"UP": 50 * 1.004 ** n * noise, "DOWN": 200 * 1.004 ** -n / noise, "FLAT": 100 + 3 * np.sin(n / 4)}, index=DAYS)
    c["NEW"] = c["UP"].where(n >= 340)
    return c, pd.Series(100 * 1.0002 ** n * np.exp(rng.normal(0, 0.002, 420)), index=DAYS)


def test_up_down_flat_and_too_new():
    c, spy = frame()
    m = trend.measure(c, spy)
    last = {w: m[w]["grade"].iloc[-1] for w in trend.WINDOWS}
    assert all(last[w]["UP"] == 3 and last[w]["DOWN"] == -3 for w in trend.WINDOWS)
    assert abs(last["12M"]["FLAT"]) < 3 and np.isnan(last["12M"]["NEW"]) and np.isnan(last["1M"]["NEW"])      # too new is not "no trend"
    assert m["6M"]["highs"].iloc[-1]["UP"] == 1 and m["6M"]["lows"].iloc[-1]["DOWN"] == -1 and m["6M"]["extreme"].iloc[-1]["DOWN"] == -1


def test_stages_mirror():
    g = lambda *v: dict(zip(trend.WINDOWS, v))
    for v, stage in (((3, 3, 2, 1, 0), "emerging"), ((2, 2, 2, 3, 3), "established"), ((0, 1, 2, 3, 3), "resting"), ((-1, -2, -1, 1, 3), "fading"), ((2, 0, 0, 0, 0), "short-lived")):
        assert trend.age(g(*v)) == ("up", stage)
        assert trend.age(g(*(-x for x in v))) == ("down", stage)
    assert trend.age(g(2, 2, 2, 3, 3), 2.5) == ("up", "stretched") and trend.age(g(-2, -2, -2, -3, -3), -2.5) == ("down", "stretched")
    assert trend.age(g(0, 0, 0, 0, 0)) == ("none", "none") and trend.age({"1M": np.nan}) == ("none", "none")


def quarters(ticker, up=True, filed_last="2026-10-30"):
    n = np.arange(12); k = 1.05 ** (n if up else -n)
    d = pd.date_range("2023-12-31", periods=12, freq="QE")
    f = [(x + pd.Timedelta(days=30)).strftime("%Y-%m-%d") for x in d]; f[-1] = filed_last
    return pd.DataFrame({"ticker": ticker, "quarter": d.strftime("%Y-%m-%d"), "filed": f, "revenue": 100 * k, "net_income": 10 * k, "operating_cash": 12 * k})


def test_growth_uses_only_what_was_filed():
    q = pd.concat([quarters("UP"), quarters("DOWN", False), quarters("OLD").iloc[:6]])
    g = growth(q, "2026-12-30")
    assert g.loc["UP", "state"] == "growing" and g.loc["DOWN", "state"] == "shrinking" and "OLD" not in g.index
    assert g.loc["UP", "quarter"] == "2026-09-30" and growth(q, "2026-10-30").loc["UP", "quarter"] == "2026-06-30"      # filed that day: usable from the next
    q.loc[q["ticker"].eq("UP") & q["quarter"].eq("2026-09-30"), "operating_cash"] = np.nan
    assert growth(q, "2026-12-30").loc["UP", "state"] == "unknown"
