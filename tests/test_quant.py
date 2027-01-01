"""The prediction layer (barstore/quant)."""
import numpy as np
import pandas as pd
import pytest

from barstore.quant import factors as Q, model as L, study as Y


def panel(days=2600, n=80, edge=0.0, seed=0, hold=21):
    """Made-up stock-days: three inputs, the first of which is worth `edge` a standard deviation over the holding time."""
    r = np.random.default_rng(seed)
    d = pd.bdate_range("2014-01-02", periods=days)
    X = (r.random((days * n, 3)) - .5).astype("float32")
    y = edge * X[:, 0] * 3.46 + r.normal(0, .08, days * n)
    z = pd.DataFrame({"date": np.repeat(d.strftime("%Y-%m-%d").to_numpy(), n), "sid": np.tile([f"S{i}" for i in range(n)], days), "session": np.repeat(np.arange(days), n), "ret": y + .005, "ex": y, "dollars": 3e8, "vol_21": .02, "si": .01})
    return X, z


def run(edge, seed=0):
    X, z = panel(edge=edge, seed=seed)
    s, _ = L.forward(X, z["ex"].to_numpy(), z["session"].to_numpy(), z["date"].str[:4].astype(int).to_numpy(), 21)
    D = Y.Days(z["date"].to_numpy(str))
    ic, p = Y.skill(D, s, z["ex"].to_numpy(), 21), Y.picks(D, z, s, 21, 10)
    return ic, p, Y.supported(ic, p)


def test_a_built_in_edge_is_found_its_mirror_too_and_chance_is_not():
    ic, p, v = run(.02)
    assert ic["early"]["low"] > 0 and ic["late"]["low"] > 0 and v["buy"] and v["short"] and v["word"]["buy"] == "supported"
    for k in range(3):
        ic, p, v = run(0.0, seed=5 + k)
        assert not v["buy"] and not v["short"] and abs(ic["late"]["mean"]) < .02


def test_a_small_edge_is_information_but_not_money():
    X, z = panel(edge=.004)
    s, _ = L.forward(X, z["ex"].to_numpy(), z["session"].to_numpy(), z["date"].str[:4].astype(int).to_numpy(), 21)
    D, z = Y.Days(z["date"].to_numpy(str)), z.assign(dollars=2e7, ret=z["ex"] - .01)
    ic = Y.skill(D, s, z["ex"].to_numpy(), 21)
    assert ic["early"]["low"] > 0 and ic["late"]["low"] > 0
    assert Y.supported(ic, Y.picks(D, z, s, 21, 10))["word"]["buy"] == "information, not money"


def test_nothing_is_learned_from_a_result_that_was_not_known():
    X, z = panel(days=1200, n=30)
    t, y = z["session"].to_numpy(), z["ex"].to_numpy()
    years = z["date"].str[:4].astype(int).to_numpy()
    a, _ = L.forward(X, y, t, years, 21, first=2017)
    start = t[years == 2017].min()
    other = np.where(t + 21 + 1 >= start, 9.0, y)                         # everything not yet sold on the day before 2017
    b, _ = L.forward(X, other, t, years, 21, first=2017)
    assert np.array_equal(a[years == 2017], b[years == 2017]) and np.isnan(a[years < 2017]).all()
    m = L.learnable(t, int(start), 21)
    assert (t[m] + 21 + 1 < start).all() and (t[m] % L.STEP == 0).all()


def test_the_logistic_model_says_chances():
    r = np.random.default_rng(0)
    X = (r.random((60_000, 2)) - .5).astype("float32")
    p = 1 / (1 + np.exp(-(-2 + 3 * X[:, 0])))
    w = L.logit(X, (r.random(len(X)) < p).astype(float))
    said = L.say(X, w, True)
    assert abs(said.mean() - p.mean()) < .01 and 1.5 < w[0] < 3 and abs(w[1]) < .15 and np.corrcoef(said, p)[0, 1] > .99


def test_days_rank_correlate_and_pick_like_pandas():
    r = np.random.default_rng(1)
    d = np.repeat(["a", "b", "c"], [50, 70, 90])
    x, y = np.round(r.normal(size=210), 1), r.normal(size=210)
    ok = r.random(210) < .9
    D, f = Y.Days(d), pd.DataFrame({"d": d, "x": x, "y": y})[ok]
    got = D.corr(D.rank(x, ok), D.rank(y, ok), ok)
    want = f.groupby("d")[["x", "y"]].apply(lambda g: g["x"].rank().corr(g["y"].rank()))
    assert got.to_numpy() == pytest.approx(want.to_numpy())
    m = D.best(y, ok, 5)
    assert all(set(np.flatnonzero(m & (d == k))) == set(f[f["d"] == k]["y"].nlargest(5).index) for k in "abc")


def test_entering_late_uses_the_old_score_of_the_same_stock():
    sid, t, s = np.array(["A", "B", "A", "B", "A"]), np.array([1, 1, 2, 2, 4]), np.array([.1, .2, .3, .4, .5])
    got = Y.later(sid, t, s, 1)
    assert np.isnan(got[[0, 1, 4]]).all() and got[2] == .1 and got[3] == .2


def test_parts_of_an_account_hold_different_names():
    from barstore.book import account as B
    T, n = 60, 40
    score = np.tile(np.arange(n, dtype="float32"), (T, 1))                # the order never changes
    px = np.full((T, n + 1), 50.0)
    M = B.Market(np.array([f"d{i:03d}" for i in range(T)]), np.array([*range(n), "SPY"], object), px, px, px, np.full(px.shape, 1e9), np.full(px.shape, .02), np.full(px.shape, .01), np.full(n + 1, T), score, np.zeros(n, int), np.ones(score.shape, "float32"))
    same = B.run(M, B.Version("x", parts=10, names=10, least=1))
    other = B.run(M, B.Version("x", parts=10, names=10, least=1, distinct=True))
    assert same["longs"].iloc[-1] == 1 and other["longs"].iloc[-1] == 10 and other["shorts"].iloc[-1] == 10 and other["largest"].iloc[-1] < .12


def test_places_are_signed_and_unknown_is_the_middle():
    n = 50
    z = pd.DataFrame({k: np.linspace(.1, 1, n) for k in {*Q.NEEDS, *Q.OWN}}).assign(date="d", e_age=5.0, e_beat=1.0)
    p = Q.places(z)
    assert p["mom"].iloc[-1] > .4 and p["back_5"].iloc[-1] < -.4 and abs(p["mom"].mean()) < 1e-6
    p = Q.places(z.assign(e_age=100.0))
    assert (p[["move", "beat", "both"]] == 0).all().all()
    f = Q.families(p)
    assert list(f) == [*Q.FAMILIES, "equal"] and f["equal"].to_numpy() == pytest.approx(f[list(Q.FAMILIES)].mean(axis=1).to_numpy())


def test_steps_of_the_wave_finder():
    from barstore.intel import lifecycle as W
    from barstore.quant import waves as V
    n = 6
    z = pd.DataFrame({k: np.zeros(n) for k in V.LIFE}).assign(d_20=0.0, vol_21=.02, r20=0)
    z.loc[0, "short_up_stage"] = W.FORMATION
    sid, t, pot = np.zeros(n, int), np.array([0, 1, 4, 5, 9, 10]), np.full(n, .9)
    s = V.steps(z, 1, sid, t, pot)
    assert s["discovery"].tolist() == [True, True, True, False, False, False] and not V.steps(z, -1, sid, t, pot)["discovery"].any()
    z.loc[1, "medium_up_size"], z.loc[2, "d_20"] = 2.5, .2
    s = V.steps(z, 1, sid, t, pot)
    assert s["qualification"].tolist()[:3] == [True, False, True] and s["readiness"].tolist()[:3] == [True, False, False]
    assert not V.steps(z, 1, sid, t, pot * 0)["qualification"].any()


def test_target_before_the_stop():
    from barstore.quant import waves as V
    z = pd.DataFrame({"up_20": [5, 5, 0, 30, 4], "dn_20": [0, 0, 9, 0, 0], "up_10": [3, 3, 0, 20, 4], "dn_10": [0, 4, 5, 0, 4]})
    assert V.first_to(z, 1, 21).tolist() == [1, 0, 0, 0, 0] and V.first_to(z, -1, 21).tolist() == [0, 0, 1, 0, 0]


def test_lists_count_right_wrong_and_missed():
    from barstore.quant import waves as V
    D = Y.Days(np.repeat(["2018-01-02", "2022-01-03"], 4))
    r = V.lists(D, np.array([4, 3, 2, 1, 1, 2, 3, 4.]), np.ones(8, bool), np.array([1, 0, 1, 0, 1, 0, 0, np.nan]), np.array([0, 1, 0, 0, 0, 0, 1, np.nan]), 2)
    assert r["early"]["right"] == .5 and r["early"]["recall"] == .5 and r["early"]["way"] == .5 and r["late"]["picks"] == 1 and r["late"]["right"] == 0 and r["late"]["wrong_way"] == 1
