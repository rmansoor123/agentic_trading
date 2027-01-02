"""The nightly board: one side a stock, the class of exactly the strategy that would be traded, every ending written once, every large move counted. How trades are followed: test_trade_follow.py, test_paper_trades.py."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import precompute_board as G  # noqa: E402
from barstore.alpha import board as B, engines as E, lessons as LS  # noqa: E402
from barstore.quant import forward as F  # noqa: E402
from barstore.trade import rules as R  # noqa: E402

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=40)]
GOOD = {"early": {"n": 500, "net": .01}, "late": {"n": 500, "net": .01}}


def evening(n=40, **k):
    z = pd.DataFrame({c: np.zeros(n) for c in (*B.NEEDS, *B.LIFE, "r_1", "momentum", "residual", "average", "count", *[f"large_{h}" for h in F.HOLDS], *[f"learned_{h}" for h in F.HOLDS], *[f"{c}_{u}_state" for c in G.CATS for u in ("up", "dn")])}, [f"T{i}" for i in range(n)])
    for e in E.NAMES:
        z[f"{e}_dir"], z[f"{e}_move"], z[f"{e}_cover"], z[f"{e}_gain"] = 0.0, 0.0, 1.0, 0.0
    return z.assign(e_age=np.nan, gap_big=np.nan, si=.01, dollars=5e8, vol_21=.02).assign(**k)


def strategy(kind, side, h):
    return R.strategy(kind, side, h, R.USUAL)


TRADES = {"evidence": {}, "use": {f"{s}|{h}": "usual plan" for s in ("buy", "short") for h in F.HOLDS}}


def find(z, evidence=None, forward=None, **k):
    n = len(z)
    return G.leads(z, k.get("swing", pd.Series(.02, z.index)), {"way": "average"}, TRADES | {"evidence": evidence or {}}, k.get("report", np.full(n, np.nan)), k.get("doubt", set()), forward or {})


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


def past(kind, side, h, **k):
    return {f"{kind}|{side}|{h}": {"strategy": strategy(kind, side, h), **GOOD, **k}}


def test_the_class_follows_the_rules():
    a = np.zeros(40)
    a[:5] = .45
    z = evening(leader_dir=a, turn_dir=a)
    e = past("leader", "buy", 42)
    assert set(find(z, e)["class"]) == {B.PAPER} and set(find(z)["class"]) == {B.RESEARCH}
    q = find(z, e, doubt={"T0"}, report=np.r_[np.nan, 1.0, np.full(38, np.nan)]).set_index("ticker")
    assert q.at["T0", "class"] == B.OBSERVE and not q.at["T0", "open"]
    assert q.at["T1", "class"] == q.at["T2", "class"] == B.PAPER                  # a coming report changes the word on the page, not the class: the past did not know it
    hard = evening(leader_dir=-a, turn_dir=-a, si=.6)
    q = find(hard, past("leader", "short", 42))
    assert set(q["class"]) == {B.RESEARCH} and not q["open"].any()


def test_evidence_of_another_strategy_is_none():
    a = np.zeros(40)
    a[:5] = .45
    z, e = evening(leader_dir=a, turn_dir=a), past("leader", "buy", 42, proven=True)
    won = {strategy("leader", "buy", 42): {"strategy": strategy("leader", "buy", 42), "passed": True, "allowed": True}}
    assert set(find(z, e, won)["class"]) == {B.VALID}
    other = {strategy("leader", "buy", 42): {"strategy": R.strategy("leader", "buy", 42, R.HELD), "passed": True, "allowed": True}}
    assert set(find(z, e, other)["class"]) == {B.PAPER}
    e["leader|buy|42"]["strategy"] = R.strategy("leader", "buy", 42, R.HELD)
    assert set(find(z, e, won)["class"]) == {B.RESEARCH}


def test_a_stock_without_a_usual_swing_is_no_opportunity():
    a = np.zeros(40)
    a[:5] = .45
    z = evening(leader_dir=a, turn_dir=a)
    q = find(z, past("leader", "buy", 42), swing=pd.Series(np.r_[np.nan, np.full(39, .02)], z.index)).set_index("ticker")
    assert not q.at["T0", "open"] and q.at["T1", "open"]


def test_why_a_finished_opportunity_ended_is_written_once():
    from test_paper_trades import world
    from barstore.trade import paper as PT
    fall = [100, 100, 99, 90, 120, *[120] * 20]
    seen = pd.DataFrame([{"id": "x", "ticker": "AAA", "kind": "leader", "class": "paper", "sd": .02, "h": 10, "t": 0, "side": 1, "dollars": 5e8, "vol_21": .02, "si": .01}])
    go = lambda n, had=None, day="d": G.endings(w := world({"AAA": fall}, n), seen, PT.standing(w, seen, R.USUAL), had, day)
    assert go(3).empty and go(5).empty                                       # stopped, but why is known when the time is over
    ends = go(12)
    assert ends["reason"].item() == "poor timing" and ends["status"].item() == "stop" and ends["net"].item() < ends["ret"].item() < 0
    pd.testing.assert_frame_equal(go(13, ends, "later"), ends)


def test_missed_moves_say_what_the_board_had_said():
    m = LS.missed(pd.Series({"A": .3, "B": .2, "C": -.4, "D": .01, "E": .5}), 10, {"buy": {"A", "C"}, "short": {"B"}}, {"A", "B", "C", "D", "E"})
    assert {(x["ticker"], x["was"]) for x in m} == {("A", "named"), ("B", "named the other way"), ("C", "named the other way"), ("E", "seen, not named")}


def test_reasons():
    f = lambda status, ret=-.05, ahead=-.01, best=.01, worst=-.05: LS.reason(status, ret, ahead, best, worst, .05, .10)
    assert f("target", .1, .1, .12) == "right" and f("target", .1, .1, .25) == "left early" and f("stop", best=.15) == "poor timing" and f("stop", worst=-.2) == "wrong way"
    assert f("stop", ahead=.02) == "market" and f("time", ret=.03) == "slow" and f("time", ret=-.01) == "nothing happened"


def test_missed_moves_at_every_holding_time_and_on_the_page(tmp_path):
    class D:
        I, T, cols = pd.Index(DAYS), 40, ["AAA", "B-B", "CCC"]
        c = o = pd.DataFrame(np.r_[np.full((5, 3), 100.0), np.full((35, 3), 200.0)], DAYS, ["AAA", "B-B", "CCC"])
        doubted = np.zeros((41, 3), int)
    (tmp_path / "engines").mkdir()
    (tmp_path / "paper/evenings").mkdir(parents=True)
    path = np.full((40, 3), 100.0)
    path[-1] = 200.0
    D.c, D.o = pd.DataFrame(path, DAYS, D.cols), pd.DataFrame(np.full((40, 3), 100.0), DAYS, D.cols)
    for h in (5, 10, 21):
        pd.DataFrame({"ticker": D.cols}).to_parquet(tmp_path / f"engines/{DAYS[-1 - h]}.parquet")
    d = DAYS[-6]
    pd.DataFrame({"id": [f"B-B-buy-leader-42-{d}", f"AAA-buy-leader-42-{d}"], "shown": [True, False]}).to_parquet(tmp_path / f"paper/evenings/{d}.parquet")
    book = pd.DataFrame({"as_of": d, "side": "buy", "ticker": ["AAA", "B-B", "CCC"], "class": ["research", "paper", "observation"]})
    m = G.misses(D, book, tmp_path, None, DAYS[-1])
    assert set(m["h"]) == {5, 10, 21}
    five = m[m["h"] == 5].set_index("ticker")
    assert five["was"].to_dict() == {"AAA": "named", "B-B": "named", "CCC": "seen, not named"} and five["page"].to_dict() == {"AAA": "no", "B-B": "yes", "CCC": "no"}
    assert m.loc[m["h"] == 10, "page"].isna().all()                          # that evening kept no page
    assert len(G.misses(D, book, tmp_path, m, DAYS[-1])) == len(m)
