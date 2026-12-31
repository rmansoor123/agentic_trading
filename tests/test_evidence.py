import numpy as np
import pandas as pd
import pytest

from barstore.lab import evidence as V, experiments as X
from barstore.system import coverage as C


def trades(edge, seed, months=150, per=30, common=.03, own=.10):
    """Trades of one month share a shock, as real ones do."""
    g = np.random.default_rng(seed); d = np.repeat(pd.date_range("2014-01-01", periods=months, freq="MS").strftime("%Y-%m-15"), per)
    return pd.Series(edge + np.repeat(g.normal(0, common, months), per) + g.normal(0, own, months * per)), pd.Series(d)


def test_the_range_holds_the_truth_and_luck_is_not_called_skill():
    r = [V.bootstrap(*trades(.004, s), 21, draws=1000) for s in range(200)]; inside = np.mean([x["low"] <= .004 <= x["high"] for x in r])
    lucky = np.mean([V.bootstrap(*trades(0, 1000 + s), 21, draws=1000)["p"] < .05 for s in range(200)])
    assert .88 <= inside <= .99 and lucky <= .10
    x, d = trades(0, 1); naive = x.std() / len(x) ** .5
    assert V.bootstrap(x, d, 21)["se"] > 1.4 * naive                          # trades that move together prove less than their number suggests


def test_the_stated_power_is_the_real_one():
    se = np.mean([V.bootstrap(*trades(0, s), 21, draws=500)["se"] for s in range(20)]); edge = V.seen(se)
    found = np.mean([V.bootstrap(*trades(edge, 500 + s), 21, draws=1000)["p"] < .05 for s in range(150)])
    assert found == pytest.approx(.8, abs=.12) and V.power(edge, se) == pytest.approx(.8) and V.seen(se, 40) > 1.4 * edge


def test_correction_for_many_tries():
    assert V.holm([.01, .04, .03]) == pytest.approx([.03, .06, .06]) and V.holm([.01], 60) == pytest.approx([.6])


def test_labels():
    r = lambda mean, low, high, p: {"mean": mean, "low": low, "high": high, "p": p, "se": .001}
    assert V.judge(r(.01, .005, .015, .0001), .004, .01, .01, .008, .01) == "under validation"
    assert V.judge(r(.01, .001, .02, .02), .8, .01, .01, .008, .01) == "promising"
    assert V.judge(r(.01, .001, .02, .02), .8, .01, .01, -.001, .01) == "inconclusive"         # gone at double costs
    assert V.judge(r(-.004, -.02, .012, .7), 1, -.01, .01, -.01, None) == "inconclusive"       # behind, yet not shown to be useless
    assert V.judge(r(-.004, -.01, .002, .9), 1, -.01, -.01, -.01, None) == "rejected"
    assert V.judge(r(.01, .005, .015, .0001), .004, .01, .01, .008, .01, usable=False) == "restricted"


def test_walking_forward_never_uses_the_year_itself():
    d = pd.Series([f"{y}-{m:02d}-15" for y in range(2014, 2021) for m in range(1, 13) for _ in range(5)]); y = d.str[:4].astype(int)
    z = pd.DataFrame({"d": d, "exit": d.str[:8] + "28", "ex": np.where(y == 2017, -.10, .01)}); z["r"] = z.ex
    w = V.walk_forward(z); assert w["years"] == 1 and w["right"] == 0                          # traded 2017 on a good past, lost, and stayed out afterwards


def test_the_kept_back_years_can_be_used_once(tmp_path):
    f = tmp_path / "x.jsonl"; row = {"date": "2026-12-30", "what": "a", "rules": ["22 buy"], "count": 1, "from": "2003-01-01", "to": "2013-12-31", "outcome": "lost"}
    X.add(row, f)
    with pytest.raises(ValueError): X.add(row, f)
    with pytest.raises(ValueError): X.add({**row, "outcome": ""}, f)
    X.add({**row, "from": "2014-01-01", "to": "2026-12-30"}, f); assert X.tried(X.read(f)) == 2


def test_strategies_without_the_dead_companies_get_no_verdict():
    assert C.use(.95, .9) == "yes" and C.use(.8, .6) == "with care" and C.use(.8, .0) == "no" and C.use(.6, .9) == "no"
    rows = [{"n": n, "period": p[0], "use": u} for n, us in ((1, "no no yes yes yes"), (2, "no yes no yes yes"), (3, "yes yes yes yes no")) for p, u in zip(C.PERIODS, us.split())]
    assert [C.since(rows, n) for n in (1, 2, 3)] == ["2014", "2018", None]
