"""Regimes: built only from the past, say `unclear` when the signs disagree, and the same for the study and for an evening."""
import numpy as np
import pandas as pd
import pytest

from barstore.regime import groups as G, market as M, stock as S


def spy(moves, start=100.0):
    return pd.Series(start * np.cumprod(1 + np.asarray(moves, float)))


def last(moves, b50=.5, b200=.5, was=None):
    s = spy(moves)
    b = pd.Series(np.full(len(s), b50 if was is None else was))
    b.iloc[-5:] = b50
    return M.table(s, b, pd.Series(np.full(len(s), b200))).iloc[-1]


R = np.random.default_rng(0)
calm = lambda n, drift: drift + R.normal(0, .004, n)


@pytest.mark.parametrize("x, name", [
    (dict(moves=calm(500, .001), b50=.8, b200=.8), "strong bullish"), (dict(moves=calm(500, .002), b50=.45, b200=.45), "weak bullish"), (dict(moves=calm(500, -.001), b50=.2, b200=.2), "strong bearish"),
    (dict(moves=np.r_[calm(400, .0005), np.tile([.03, -.029], 20)], b50=.6, b200=.6), "stress"), (dict(moves=calm(500, -.001), b50=.7, b200=.2, was=.3), "recovery"), (dict(moves=calm(500, .001), b50=.3, b200=.6, was=.7), "rolling over"),
    (dict(moves=np.tile([.004, -.004], 250), b50=.5, b200=.5), "range"), (dict(moves=calm(500, -.001), b50=.6, b200=.9, was=.6), "weak bearish")])
def test_market_states(x, name):
    assert M.STATES[int(last(**x)["state"])] == name


def test_signs_that_disagree_are_unclear():
    m = np.r_[calm(300, .002), np.full(10, -.03), calm(12, 0)]                   # far below its average of 50 sessions, still above that of 200, few stocks hold up, and no fast turn in breadth
    x = last(m, b50=.3, b200=.3)
    assert M.STATES[int(x["state"])] in ("unclear", "stress", "weak bearish", "weak bullish")
    y = M.table(spy(calm(500, .001)), pd.Series(np.full(500, np.nan)), pd.Series(np.full(500, .8))).iloc[-1]
    assert y["state"] == M.UNCLEAR                                               # a fact is missing: no class is forced


def test_a_new_state_forms_before_it_is_confirmed():
    b = pd.Series(np.full(500, .8))
    b.iloc[-3:] = .45
    x = M.table(spy(calm(500, .001)), b, pd.Series(np.full(500, .8)))
    z = x.iloc[-1]
    assert M.STATES[int(z["state"])] == "weak bullish" and z["forming"] and M.STATES[int(z["confirmed"])] == "strong bullish" and z["days"] == 3
    assert M.say(z)["sure"] == .8


def test_the_market_knows_nothing_of_the_future():
    m, b = R.normal(0, .01, 700), pd.Series(R.uniform(.2, .8, 700))
    whole = M.table(spy(m), b, b)
    for n in (400, 555, 699):
        pd.testing.assert_series_equal(M.table(spy(m)[:n], b[:n], b[:n]).iloc[-1], whole.iloc[n - 1])


def prices(T=160, g=9, each=6, seed=1):
    r = np.random.default_rng(seed)
    label = np.repeat([f"G{i}" for i in range(g)], each)
    c = pd.DataFrame(100 * np.exp(np.cumsum(r.normal(0, .01, (T, g * each)), 0)))
    return c, label


def test_group_states():
    T = 160
    c, label = prices()
    path = np.ones((T, 9)).cumsum(0) * 0
    path[-63:, 0] = .004                                                        # ahead all along, and no faster
    path[-63:-21, 1], path[-21:, 1] = .003, .008                                # ahead and faster
    path[-63:-21, 2], path[-21:, 2] = -.008, .006                               # was last, now ahead
    path[-63:-21, 3], path[-21:, 3] = .008, -.004                               # was first, now behind
    path[-63:, 4] = -.006                                                       # behind all along
    c = pd.DataFrame(100 * np.exp(np.cumsum(path[:, np.repeat(np.arange(9), 6)] + np.random.default_rng(2).normal(0, .0005, (T, 54)), 0)))
    ok = pd.DataFrame(True, c.index, c.columns)
    s = G.states(c, ok, label, pd.Series(np.linspace(100, 90, T)))
    got = {k: G.STATES[v] for k, v in s["state"].iloc[-1].items()}
    assert got["G1"] == "accelerating" and got["G0"] in ("established", "accelerating") and got["G2"] == "recovery" and got["G3"] == "deteriorating" and got["G4"] == "lagging"
    assert s["apart"].iloc[-1]["G1"] and not s["apart"].iloc[-1]["G4"]          # the fund fell: a group that rose went its own way
    cut = G.states(c[:140], ok[:140], label, pd.Series(np.linspace(100, 90, T))[:140])
    assert (cut["state"].iloc[-1] == s["state"].iloc[139]).all()


def test_a_group_of_four_is_told_by_its_sector():
    c, _ = prices(g=9, each=6)
    label = np.array(["small"] * 4 + ["big"] * 50)
    sector = np.array(["A"] * 27 + ["B"] * 27)
    ok = pd.DataFrame(True, c.index, c.columns)
    m = pd.Series(np.ones(len(c)))
    i, s = G.states(c, ok, label, m), G.states(c, ok, sector, m)
    x = G.of_stocks(i, s, label, sector, "ahead_63")
    assert x[-1, 0] == s["ahead_63"]["A"].iloc[-1] and x[-1, 30] == i["ahead_63"]["big"].iloc[-1]


def test_first_sign_in_a_month():
    x = np.zeros((60, 1), bool)
    x[[5, 6, 20, 41, 50], 0] = True
    assert np.flatnonzero(G.first(x, 21)[:, 0]).tolist() == [5, 41]             # 20 is within 21 sessions of 6


def rows(n=100):
    r = np.random.default_rng(3)
    z = pd.DataFrame({k: r.normal(0, .1, n) for k in S.NEED})
    return z.assign(m_spy_21=.0, m_spy_63=.0, micro_up_stage=0, short_up_stage=0)


def test_form_of_a_stock():
    z = rows()
    z.loc[0, "short_up_stage"] = 2
    z.loc[1, ["r_126", "d_50", "r_5"]] = [2, .1, -2]
    z.loc[2, ["r_63", "r_21"]] = [-3, 3]
    z.loc[3, ["tight", "d_20", "r_126", "r_63"]] = [-3, 0, 0, 0]
    z.loc[4, ["tight", "d_50", "slope_50", "r_63", "r_21", "r_5"]] = [3, .2, .2, 1, 0, 0]
    x = S.describe(z, np.full(100, .02))
    assert [S.FORMS[i] for i in x["form"][:5]] == ["breakout", "pullback", "reversal", "consolidation", "trending"]
    assert x["quiet"][3] > .99 and x["faster"][2]


def test_turns_form_first_and_are_confirmed_later_without_the_future():
    r = np.random.default_rng(4)
    T, N = 200, 30
    a = {k: np.sort(r.random((T, N)), 1)[:, r.permutation(N)].astype("float32") for k in ("half", "month", "quarter", "width", "buying")}
    a["d_200"] = r.normal(0, .1, (T, N)).astype("float32")
    a["half"][:, 0], a["month"][:, 0], a["quarter"][:, 0] = .2, .1, .1
    a["month"][100:, 0], a["quarter"][112:, 0] = .9, .7
    last_ = (100 * np.exp(np.cumsum(r.normal(0, .02, (T, N)), 0))).astype("float32")
    hi, sd = pd.DataFrame(last_).rolling(20, min_periods=1).max().to_numpy(), np.full((T, N), .02, "float32")
    x = S.turns(a, last_, hi, sd)
    on, slow = x["strength"]
    assert np.flatnonzero(on[:, 0]).tolist() == [100] and S.confirm("strength", np.array([100]), np.array([0]), slow, last_, sd).tolist() == [12]
    for k in x:
        cut = S.turns({n: v[:150] for n, v in a.items()}, last_[:150], hi[:150], sd[:150])[k][0]
        assert (cut == x[k][0][:150]).all()
    t, j = np.nonzero(x["expansion"][0])
    k = S.confirm("expansion", t, j, None, last_, sd)
    i = np.flatnonzero(k > 0)[0]
    assert last_[t[i] + k[i], j[i]] >= last_[t[i], j[i]] * (1 + .02 * 21 ** .5) > last_[t[i] + k[i] - 1, j[i]]
