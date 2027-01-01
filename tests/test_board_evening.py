"""The nightly board: one side a stock, plans followed by the tested rule, every ending written once, every large move counted."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import precompute_board as G  # noqa: E402
from barstore.alpha import board as B, engines as E, lessons as LS, plans as P  # noqa: E402
from barstore.quant import forward as F  # noqa: E402

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=40)]
GOOD = {"early": {"n": 500, "net": .01}, "late": {"n": 500, "net": .01}}


def evening(n=40, **k):
    z = pd.DataFrame({c: np.zeros(n) for c in (*B.NEEDS, *B.LIFE, "r_1", "momentum", "residual", "average", "count", *[f"large_{h}" for h in F.HOLDS], *[f"learned_{h}" for h in F.HOLDS], *[f"{c}_{u}_state" for c in G.CATS for u in ("up", "dn")])}, [f"T{i}" for i in range(n)])
    for e in E.NAMES:
        z[f"{e}_dir"], z[f"{e}_move"], z[f"{e}_cover"], z[f"{e}_gain"] = 0.0, 0.0, 1.0, 0.0
    return z.assign(e_age=np.nan, gap_big=np.nan, si=.01, dollars=5e8, vol_21=.02).assign(**k)


def find(z, evidence=None, **k):
    n = len(z)
    return G.leads(z, pd.Series(.02, z.index), {"evidence": evidence or {}, "way": "average"}, k.get("report", np.full(n, np.nan)), k.get("doubt", set()), {})


def test_an_evening_with_nothing_is_an_empty_board():
    assert find(evening()).empty


def test_a_stock_that_fits_both_ways_is_on_one_side_or_on_none():
    up = np.zeros(40)
    up[0] = up[1] = .45
    dn = np.zeros(40)
    dn[0] = dn[1] = -.45
    z = evening(turn_dir=up, turn_gain=np.sign(up), leader_dir=dn)
    assert find(z).empty                                                 # one engine each way: no side
    third = np.zeros(40)
    third[0] = .45
    q = find(z.assign(catalyst_dir=third))
    assert set(q["ticker"]) == {"T0"} and set(q["side"]) == {"buy"} and set(q["class"]) == {B.OBSERVE}


def test_the_class_follows_the_rules():
    a = np.zeros(40)
    a[:5] = .45
    z = evening(leader_dir=a, turn_dir=a)
    e = {"leader|buy|42": {"plan": GOOD, "held": GOOD}}
    assert set(find(z, e)["class"]) == {B.PAPER} and set(find(z)["class"]) == {B.RESEARCH}
    q = find(z, e, doubt={"T0"}, report=np.r_[np.nan, 1.0, np.full(38, np.nan)]).set_index("ticker")["class"]
    assert q["T0"] == q["T1"] == B.OBSERVE and q["T2"] == B.PAPER
    hard = evening(leader_dir=-a, turn_dir=-a, si=.6)
    assert set(find(hard, {"leader|short|42": {"plan": GOOD, "held": GOOD}})["class"]) == {B.RESEARCH}


class Prices:
    def __init__(self, path):
        self.I, self.T, self.N = DAYS[:len(path)], len(path), 1
        self.c = self.o = self.h = self.l = pd.DataFrame({"A": path}, self.I, dtype=float)
        self.cols, self.pos, self.doubted = ["A"], {"A": 0}, np.zeros((self.T + 1, 1), int)
        self.spy = pd.Series(100.0, self.I)


BOOK = pd.DataFrame([{"as_of": DAYS[0], "ticker": "A", "side": "buy", "kind": "leader", "h": 10, "swing": .02, "class": "paper", "stop": 95.0, "target": 109.0, "close": 100.0}])


def test_a_lead_is_followed_and_its_ending_is_written_once():
    falls = [100, 100, 99, 90, 120, 120, 120, 120, 120, 120, 120, 120]
    now, ends = G.follow(Prices(falls[:3]), BOOK, None, pd.DataFrame(), "x")
    assert now["status"].item() == P.RUNNING and ends.empty
    now, ends = G.follow(Prices(falls[:5]), BOOK, None, pd.DataFrame(), "x")
    assert now["status"].item() == "stop" and now["ret"].item() == pytest.approx(-.10) and ends.empty      # why it ended is known when the time is over
    now, ends = G.follow(Prices(falls), BOOK, None, pd.DataFrame(), "first")
    assert ends["reason"].item() == "poor timing" and ends["known_on"].item() == "first"
    again = G.follow(Prices(falls), BOOK, ends, pd.DataFrame(), "second")[1]
    pd.testing.assert_frame_equal(again, ends)


def test_a_doubtful_price_gives_no_ending():
    D = Prices([100, 100, 99, 300, 300, 300, 300, 300, 300, 300, 300, 300])
    D.doubted[4:] = 1
    now, ends = G.follow(D, BOOK, None, pd.DataFrame(), "x")
    assert now["ret"].isna().all() and "doubtful" in now["status"].item() and ends.empty


def test_progress_and_the_study_agree_on_a_finished_plan():
    r = np.random.default_rng(3)
    c = 100 * np.exp(np.cumsum(r.normal(0, .02, (60, 30)), 0))
    o = c * np.exp(r.normal(0, .01, c.shape))
    w = {"open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * .99, "close": c}
    sw = np.full(c.shape, .02)
    for side in (1, -1):
        t, j = np.full(30, 5), np.arange(30)
        f = P.follow(w, sw, t, j, side, 21)
        for k in range(30):
            x = P.progress(w, .02, 5, k, side, 21)
            assert (x["ret"] is None) == np.isnan(f["ret"][k])
            if x["ret"] is not None:
                assert x["ret"] == pytest.approx(f["ret"][k]) and x["days"] == f["days"][k] and x["status"] == P.WORDS[f["how"][k]]


def test_missed_moves_say_what_the_board_had_said():
    m = LS.missed(pd.Series({"A": .3, "B": .2, "C": -.4, "D": .01, "E": .5}), 10, {"buy": {"A", "C"}, "short": {"B"}}, {"A", "B", "C", "D", "E"})
    assert {(x["ticker"], x["was"]) for x in m} == {("A", "named"), ("B", "named the other way"), ("C", "named the other way"), ("E", "seen, not named")}


def test_reasons():
    f = lambda status, ret=-.05, ahead=-.01, best=.01, worst=-.05: LS.reason(status, ret, ahead, best, worst, .05, .10)
    assert f("target", .1, .1, .12) == "right" and f("target", .1, .1, .25) == "left early" and f("stop", best=.15) == "poor timing" and f("stop", worst=-.2) == "wrong way"
    assert f("stop", ahead=.02) == "market" and f("time", ret=.03) == "slow" and f("time", ret=-.01) == "nothing happened"


def test_a_halted_lead_has_no_ending_before_it_trades_again():
    flat, nan = [100.0] * 9, float("nan")
    path = [*flat, nan, nan]                                             # entry at 1, last day 10: halted since 9
    now, ends = G.follow(Prices(path), BOOK, None, pd.DataFrame(), "x")
    assert now["status"].item() == P.RUNNING and ends.empty
    now, ends = G.follow(Prices([*path, nan, 97.0]), BOOK, None, pd.DataFrame(), "x")
    assert ends["status"].item() == P.WORDS[P.TIME] and ends["ret"].item() == pytest.approx(-.03)
    assert G.follow(Prices([*path, *[nan] * P.GONE]), BOOK, None, pd.DataFrame(), "x")[1]["ret"].item() == pytest.approx(0)
