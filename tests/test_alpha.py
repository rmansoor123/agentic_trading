"""Phase 6: the engines know nothing of tomorrow, the plan is counted the hard way, the board names nothing that does not fit."""
import numpy as np
import pandas as pd
import pytest

from barstore.alpha import board as B, engines as E, fusion as U, plans as P
from barstore.intel import lifecycle as W


def bars(*rows):
    a = np.array(rows, float)
    return {k: a[:, [i]] for i, k in enumerate(("open", "high", "low", "close"))}


SW = lambda n, s=.02: np.full((n, 1), s)
T, J = np.array([0]), np.array([0])


def test_the_stop_comes_first_when_both_are_touched_on_one_day():
    w = bars((100, 100, 100, 100), (100, 120, 80, 100), (100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 100, 100))
    r = P.follow(w, SW(6), T, J, 1, 4)
    assert r["how"][0] == P.STOPPED and r["ret"][0] == pytest.approx(-.75 * .02 * 2)


def test_a_price_that_opens_beyond_the_stop_or_target_is_left_at_the_open():
    base = [(100, 100, 100, 100), (100, 101, 99, 100)]
    tail = [(100, 100, 100, 100)] * 4
    assert P.follow(bars(*base, (80, 81, 79, 80), *tail), SW(7), T, J, 1, 4)["ret"][0] == pytest.approx(-.2)
    assert P.follow(bars(*base, (130, 131, 50, 60), *tail), SW(7), T, J, 1, 4)["ret"][0] == pytest.approx(.3)
    assert P.follow(bars(*base, (130, 131, 129, 130), *tail), SW(7), T, J, -1, 4)["ret"][0] == pytest.approx(-.3)


def test_an_open_too_far_is_not_bought_and_an_unfinished_trade_says_nothing():
    w = bars((100, 100, 100, 100), (104, 104, 104, 104), (104, 104, 104, 104), (104, 104, 104, 104))
    assert np.isnan(P.follow(w, SW(4), T, J, 1, 2)["ret"][0]) and P.follow(w, SW(4), T, J, -1, 2)["how"][0] != P.UNFILLED
    assert np.isnan(P.follow(w, SW(4), T, J, -1, 4)["ret"][0])


def test_the_plan_of_tonight_is_the_plan_that_was_tested():
    for side in (1, -1):
        x = P.tonight(50.0, .02, side, 10, .003)
        a, b = P.distances(.02, 10)
        assert x["stop"] == pytest.approx(50 * (1 - side * a)) and x["target"] == pytest.approx(50 * (1 + side * b)) and x["zone"][0] < 50 < x["zone"][1]


def test_runs_count_sessions_in_a_row():
    s = np.array([[1], [1], [0], [0], [1]], bool)
    a = np.array([[0], [0], [1], [1], [0]], bool)
    assert E.run_length(s, a)[:, 0].tolist() == [1, 2, -1, -2, 1]


def test_places_are_even_and_skip_the_untradable():
    x = np.array([[3.0, 1, 2, 99, np.nan]])
    p = E.places(x, np.array([[1, 1, 1, 0, 1]], bool))[0]
    assert p[:3].tolist() == pytest.approx([1 / 3, -1 / 3, 0]) and np.isnan(p[3:]).all()


def day(n=10, **k):
    z = pd.DataFrame({c: np.zeros(n) for c in (*B.NEEDS, *B.LIFE, "momentum", "residual", "large")})
    for e in E.NAMES:
        z[f"{e}_dir"], z[f"{e}_move"], z[f"{e}_cover"], z[f"{e}_gain"] = 0.0, 0.0, 1.0, 0.0
    z["e_age"] = z["gap_big"] = np.nan
    return z.assign(**k)


def test_a_quiet_day_has_no_opportunities():
    for side in (1, -1):
        assert not any(m.any() for v in B.kinds(day(), side).values() for m in v.values())


def test_kinds_mirror_for_shorts():
    r = np.random.default_rng(0)
    z = day(200, **{f"{e}_dir": r.uniform(-.5, .5, 200) for e in E.NAMES}, r_5=r.normal(size=200), r_126=r.normal(size=200), d_50=r.normal(size=200), turn_gain=r.normal(size=200), r_63=r.normal(size=200), squeeze_move=.5)
    m = z.copy()
    for c in (*[f"{e}_dir" for e in E.NAMES], "r_5", "r_126", "d_50", "turn_gain", "r_63"):
        m[c] = -m[c]
    a, b = B.kinds(z, 1), B.kinds(m, -1)
    for k in a:
        for h in a[k]:
            np.testing.assert_array_equal(a[k][h], b[k][h], err_msg=k)
    assert a["leader"][42].any() and a["pullback"][5].any()


def test_a_candidate_needs_two_engines_and_none_against():
    z = day(4, turn_dir=[.4, .4, .4, .4], leader_dir=[.4, 0, .4, .4], catalyst_dir=[0, 0, -.4, 0])
    assert B.candidate(z, 1).tolist() == [True, False, False, True]
    assert not B.candidate(z, -1).any()


def test_nothing_is_validated_without_its_own_forward_record():
    e = {"strategy": "a", "early": {"n": 500, "net": .01}, "late": {"n": 500, "net": .01}, "proven": True}
    f = {"strategy": "a", "passed": True, "allowed": True}
    c = lambda fits=True, near=True, hard=False, name="a", past=e, forward=f: B.classify(fits, near, hard, name, past, forward)
    assert c() == B.VALID and c(forward=None) == B.PAPER and c(past={**e, "proven": False}) == B.PAPER and c(forward={**f, "passed": False}) == B.PAPER == c(forward={"strategy": "a", "over": 25, "low": .001})
    assert c(hard=True) == c(near=False) == c(past=None) == B.RESEARCH and c(fits=False) == B.OBSERVE
    assert c(past={**e, "early": {"n": 99, "net": .1}}) == B.RESEARCH and c(past={**e, "late": {"n": 500, "net": -.1}}) == B.RESEARCH


def test_evidence_of_another_plan_is_no_evidence():
    e = {"strategy": "a", "early": {"n": 500, "net": .01}, "late": {"n": 500, "net": .01}, "proven": True}
    assert B.classify(True, True, False, "b", e, {"strategy": "b", "passed": True}) == B.RESEARCH
    assert B.classify(True, True, False, "a", e, {"strategy": "b", "passed": True}) == B.PAPER


def test_every_stage_has_one_state():
    s = np.arange(7)
    assert B.state(s, np.zeros(7, bool), np.ones(7, bool)).tolist() == [0, 1, 2, 3, 5, 7, 7]
    assert B.state(s, np.ones(7, bool), np.zeros(7, bool)).tolist() == [0, 1, 2, 4, 6, 7, 7]
    assert W.STAGES == ("none", "formation", "ignition", "expansion", "maturity", "decay", "failed")
