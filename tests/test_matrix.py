"""Strategies under conditions (barstore/intel/matrix.py)."""
import numpy as np
import pandas as pd

from barstore.intel import matrix as M


def trades(n=6000, edge=0.0, cond=0, seed=0):
    r = np.random.default_rng(seed)
    d = np.sort(r.choice(pd.bdate_range("2014-01-02", "2026-06-30").strftime("%Y-%m-%d").to_numpy(), n))
    z = pd.DataFrame({"rule": "x", "hold": 21, "d": d, "ticker": "A", "category": "short", "kind": "trend", "side": 1, **{a: r.integers(0, len(v[1]), n) for a, v in M.AXES.items()}})
    ex = r.normal(0, .05, n) + edge * (z["swings"] == cond)
    return z.assign(ex=ex, net=ex + .002, cost=.002)


def test_a_planted_edge_is_found_and_held_and_luck_finds_little():
    z = trades(edge=.02)
    cells = M.matrix(z, None)
    s = M.confirm(cells)
    mine = next(c for c in cells if c["axis"] == "swings" and c["value"] == "calm third")
    assert mine["found"] and mine["held"] and mine["label"] == "positive" and s["held"] >= 1
    assert M.by_luck(trades(), 1) <= 5


def test_money_lost_is_not_the_same_as_unclear():
    z = trades()
    lose = M.matrix(z.assign(net=z["net"] - .03), None)
    M.confirm(lose)
    assert next(c for c in lose if c["axis"] == "all")["label"] == "negative"
    plain = M.matrix(z, None)
    M.confirm(plain)
    assert next(c for c in plain if c["axis"] == "all")["label"] == "inconclusive"


def test_inside_compares_with_the_same_setup_and_month():
    z = trades(edge=.02)
    month = pd.factorize(z["d"].str[:7])[0]
    z["ex"] += .05 * np.sin(month)                                                       # good and bad months for everybody
    r = M.inside(z, (z["swings"] == 0))
    assert abs(r["learn"]["mean"] - .02) < .006 and r["learn"]["low"] > 0 and r["check"]["low"] > 0


def test_conditions_of_a_day():
    f = pd.DataFrame({"ticker": list("ABC"), "date": "2024-01-02", "sector": "S", "industry": "I", "m_spy_200": .05, "m_spy_63": .04, "m_above200": .6, "m_vol": .01, "dollars": [3e8, 6e7, 2e7], "vol_21": [.01, .02, .03], "e_age": [2, 60, np.nan], "e_beat": 1.0, "e_move": .1,
                      "cap": [2e10, 5e9, np.nan], "r_126": [.1, .2, .3], "r_5": 0.0, "si": .1, "hi_252": 0.0, "margin": .1})
    c = M.conditions(f, pd.DataFrame({"date": ["2024-01-02"], "kind": "sector", "name": "S", "state": "fading"}))
    assert c["market"].tolist() == [0] * 3 and c["sector"].tolist() == [2] * 3 and c["industry"].tolist() == [-1] * 3
    assert c["dollars"].tolist() == [0, 1, 2] and c["swings"].tolist() == [0, 1, 2] and c["report"].tolist() == [0, 1, -1] and c["size"].tolist() == [0, 1, -1]


def test_pairs():
    r = np.random.default_rng(0)
    d = pd.bdate_range("2014-01-02", "2025-12-31").strftime("%Y-%m-%d").to_numpy()
    n = 3000
    a = pd.DataFrame({"rule": "a", "side": 1, "ticker": r.choice(list("ABCDEFGHIJ"), n), "d": r.choice(d, n), "hold": 21})
    a["ex"] = r.normal(0, .05, n)
    b = a.sample(1200, random_state=1).assign(rule="b")
    c = a.sample(1000, random_state=2).assign(rule="c", side=-1)
    out = {(x["a"], x["b"]): x for x in M.together(pd.concat([a, b, c]).assign(net=0.0))}
    assert out["a", "b"]["kind"] == "redundant" and out["a", "c"]["kind"] == "conflicting"


def test_a_name_given_after_the_entry_is_no_agreement():
    """Rule b names a stock two sessions after a did, but only when it rose. Knowing that later must not make a look good."""
    r = np.random.default_rng(0)
    d = pd.bdate_range("2014-01-02", "2025-12-31").strftime("%Y-%m-%d").to_numpy()
    n = 6000
    k = np.sort(r.integers(0, len(d) - 5, n))
    a = pd.DataFrame({"rule": "a", "side": 1, "ticker": [f"T{i}" for i in r.integers(0, 400, n)], "d": d[k], "hold": 5, "ex": r.normal(0, .05, n), "net": 0.0})
    fill = pd.DataFrame({"rule": "c", "side": -1, "ticker": "Z", "d": d, "hold": 5, "ex": 0.0, "net": 0.0})
    later = a.assign(rule="b", d=d[k + 2])[a["ex"] > .02]
    later = pd.concat([later, later.assign(ticker="Y")])                                  # b is the larger... the rarer rule is the one that is judged
    later = pd.concat([later, later.assign(ticker="X"), later.assign(ticker="W")])
    pair = next(x for x in M.together(pd.concat([a, later, fill])) if (x["a"], x["b"]) == ("a", "b"))
    assert pair["of"] == "a" and pair["kind"] != "complementary" and (pair["learn"] is None or pair["learn"]["low"] < .005)
