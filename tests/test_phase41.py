"""Phase 4.1: one test for each repaired defect; every one of them failed on the code of Phase 4."""
import dataclasses

import numpy as np
import pandas as pd
import pytest

from barstore.book import account as A
from barstore.intel import answers as W, forward, matrix as M
from barstore.lab import engine as E, execution as X
from test_book_account import market


# 1 grading
def rule(n=6000, edge=0.0, net=0.0, seed=0, name="x", hold=21, noise=.05):
    r = np.random.default_rng(seed)
    days = pd.bdate_range("2014-01-02", "2026-06-30")
    i = np.sort(r.choice(len(days) - 30, n))
    ex = r.normal(edge, noise, n)
    return pd.DataFrame({"rule": name, "hold": hold, "d": days[i].strftime("%Y-%m-%d"), "end": days[i + hold].strftime("%Y-%m-%d"), "ticker": "A", "side": 1, **{a: r.integers(0, len(v[1]), n) for a, v in M.AXES.items()}, "ex": ex, "net": ex + net, "cost": .002})


def whole(z):
    c = [{"rule": k, "axis": "all", "value": "all", **M.cell(g, int(g["hold"].iloc[0]))} for k, g in z.groupby("rule")]
    M.confirm(c)
    return c


def test_a_whole_strategy_with_an_edge_is_called_positive():
    c = whole(rule(edge=.01))[0]
    assert (c["money"], c["lead"], c["risk"], c["confidence"], c["label"]) == ("positive", "ahead", "good", "held", "positive")


def test_money_and_lead_are_two_answers():
    c = whole(rule(edge=.0, net=.02))[0]                                 # a rising market: money without a lead
    assert c["money"] == "positive" and c["lead"] == "inconclusive"
    c = whole(rule(edge=.01, net=-.03))[0]                               # a falling one: a lead without money
    assert c["money"] == "negative" and c["lead"] == "ahead" and c["risk"] == "poor"


def test_a_trade_that_ends_after_the_learning_years_is_not_learned_from():
    z = rule()
    late = (z["d"] < M.SPLIT) & (z["end"] >= M.SPLIT)
    c = whole(z.assign(net=np.where(late, 100.0, z["net"])))[0]
    assert late.sum() > 5 and c["learn"]["n"] == int((z["end"] < M.SPLIT).sum()) and abs(c["learn"]["net"]["mean"]) < 1


# 9 made-up rules through the same code
def test_the_engine_finds_a_good_rule_a_bad_rule_and_nothing_in_a_hundred_random_ones():
    z = pd.concat([rule(n=1500, edge=.01, name="good"), rule(n=1500, edge=-.01, name="bad", seed=1), *[rule(n=1500, name=f"r{k}", seed=10 + k) for k in range(100)]], ignore_index=True)
    c = {x["rule"]: x for x in whole(z)}
    assert c["good"]["money"] == "positive" and c["good"]["lead"] == "ahead" and c["bad"]["money"] == "negative" and c["bad"]["lead"] == "behind"
    assert sum(c[f"r{k}"]["money"] in ("positive", "negative") or c[f"r{k}"]["lead"] in ("ahead", "behind") for k in range(100)) <= 5


# 2 limits at the fill
def gap(M_, s, size, seed=3):
    """Every stock opens on session s far from its last close, and stays there."""
    f = np.exp(np.random.default_rng(seed).normal(size, .05, M_.open.shape[1]))
    M_.open[s:] *= f
    M_.close[s:] *= f
    M_.raw[s:] *= f
    return M_


@pytest.mark.parametrize("both", [True, False])
def test_limits_hold_at_the_price_paid(both):
    for s, size in ((1, .2), (6, .15), (6, -.15), (11, .3)):
        d = A.run(gap(market(), s, size), A.Version("x", 5, both=both))
        assert np.nanmax(d["filled_gross"]) <= (A.GROSS if both else 1) + 1e-9
        assert both or d["cash"].min() >= -1e-6


def test_orders_are_whole_shares_also_when_cut():
    M_, log = gap(market(dollars=3e6), 1, .25), []
    M_.raw[:] = M_.close * 3                                              # three adjusted units a share
    A.run(M_, A.Version("x", 5), log=log)
    shares = np.array([q / (M_.raw[max(s - 1, 0), j] / M_.close[max(s - 1, 0), j]) for s, j, q, _, _ in log])
    assert len(shares) > 50 and np.allclose(shares, np.round(shares), atol=1e-6)


def test_a_margin_call_cuts_everything_back():
    M_ = market(T=40)
    d0 = A.run(M_, A.Version("x", 30))
    held = d0.iloc[5]
    M_.close[10:, :-1] = M_.close[9, :-1] * np.where(M_.score[0] < np.median(M_.score[0]), 1.7, .75)      # shorts explode, longs fall
    M_.open[11:], M_.raw[10:] = M_.close[10:-1], M_.close[10:]
    d = A.run(M_, A.Version("x", 30))
    assert held["shorts"] > 0 and d["call"].any()
    k = int(np.argmax(d["call"].to_numpy()))
    after = d.iloc[k + 1]
    assert (after["long"] - after["short"] + abs(after["hedge"])) / after["equity"] <= A.GROSS * 1.05


# 3 and 4 what is not known, and capital that is stuck
def stopped(at=20, proven=True, T=60):
    M_ = market(T=T, flat=True)
    M_.open[at + 1:, :5] = np.nan
    M_.score[at + 1:, :5] = np.nan
    M_.score[:, :5] = np.where(np.isfinite(M_.score[:, :5]), 9, np.nan)
    M_.settle[:5] = at + E.GONE if proven else T
    return M_


def test_the_account_does_not_know_that_a_price_is_the_last():
    a, b = A.run(stopped(), A.Version("x", 5), times=0), A.run(dataclasses.replace(stopped(), settle=np.full(41, 60)), A.Version("x", 5), times=0)
    pd.testing.assert_frame_equal(a.iloc[:20 + E.GONE], b.iloc[:20 + E.GONE])


def test_capital_comes_back_only_with_a_proven_ending():
    p, u = A.run(stopped(), A.Version("x", 60, both=False), times=0), A.run(stopped(proven=False), A.Version("x", 60, both=False), times=0)
    assert p["cash"].iloc[20 + E.GONE - 1] < p["cash"].iloc[20 + E.GONE] and p["stuck"].iloc[-1] == 0
    assert u["cash"].iloc[-1] == u["cash"].iloc[21] and u["stuck"].iloc[-1] > 0
    assert A.run(stopped(proven=False), A.Version("x", 60, both=False), times=0, lost_worth=0)["equity"].iloc[-1] < u["equity"].iloc[-1]


def test_an_account_cut_off_on_a_day_is_the_same_until_then():
    M_, v = market(T=80), A.Version("x", parts=5)
    short = dataclasses.replace(M_, **{k: getattr(M_, k)[:50] for k in ("days", "open", "close", "raw", "dollars", "swing", "short", "score", "beta")}, settle=np.full(41, 50))
    pd.testing.assert_frame_equal(A.run(M_, v).iloc[:50], A.run(short, v))


def test_a_trade_account_waits_for_the_money_of_a_stock_that_stopped():
    T = 40
    c = np.ones((T, 2))
    c[11:, 0] = np.nan
    w = {k: c.copy() for k in ("open", "high", "low", "close")} | {"atr": np.ones((T, 2))}
    sig = np.zeros((T, 2), bool)
    sig[2, 0], sig[12, 1] = True, True
    z = E.simulate(w, sig, 1, out=E.Exit(days=20), cost=0.0)
    d = E.portfolio(z, w, 1, slots=1)
    assert set(z["how"]) == {"stopped trading", "time"} and (d["held"].iloc[3:20] == 1).all() and d["cash"].iloc[15] < 1e-9


def test_a_jump_counts_only_when_the_trading_confirms_it():
    c, v = np.full((40, 4), 10.0), np.full((40, 4), 1e6)
    c[30:, 0], v[30, 0] = 30.0, 9e7                                       # a real squeeze
    c[30:, 1] = 200.0                                                     # a reverse split nobody recorded
    c[25:30, 2], c[30:, 2], v[30, 2] = np.nan, 3.0, 9e7                   # back after a halt at another price: not known what happened
    c[30:, 3], v[30, 3] = 4.0, 9e7                                        # a real crash
    bad = A.unbelievable(c, v)
    assert bad[30].tolist() == [False, True, True, False] and bad.sum() == 2


# 5 maturity
def test_a_trade_stopped_early_counts_once_its_time_is_over():
    row = {"as_of": "a", "ticker": "A", "category": "short", "kind": "trend", "side": "buy", "status": "completed", "reason": "", "entered": "b", "left": "c", "how": "stop", "net": -.05, "ex": -.04, "net_hard": -.05, "worst": -.05, "full": False, "shown": True}
    early = pd.DataFrame([row])
    book, kept, _ = forward.settle(None, early, "2027-01-08")
    assert forward.judge(kept)["over"] == 0
    book, kept, changed = forward.settle(book, early.assign(full=True), "2027-03-08")
    assert changed == 0 and kept["net"].iloc[0] == -.05 and forward.judge(kept)["over"] == 1 and forward.judge(kept)["ripe"]["completed"] == 1


# 6 wave labels: yes, no, unknown
def follow(T=40, **k):
    c = np.full((T, 1), 100.0)
    own, sd = np.zeros((T, 1)), np.full((T, 1), .01)
    return W.follow({"open": c, "high": c, "low": c}, own, sd, np.array([5]), np.array([0]), horizons=(5, 21), **k)


def test_a_window_with_a_hole_says_neither_yes_nor_no():
    doubt = np.zeros((41, 1), int)
    doubt[13:] = 1                                                        # session 12 is doubtful: after 5 sessions, within 21
    f = follow(doubted=doubt)
    assert f["up_5"][0] == 0 and np.isnan(f["up_21"][0]) and np.isnan(f["size_21"][0])
    f = follow(lost_at=np.array([15]))
    assert f["up_5"][0] == 0 and np.isnan(f["dn_21"][0]) and follow(lost_at=np.array([40]))["dn_21"][0] == 0


# 7 places of the evening
def crowd(days=1500, n=20, seed=0):
    r = np.random.default_rng(seed)
    d = np.repeat(pd.bdate_range("2018-06-01", periods=days).strftime("%Y-%m-%d").to_numpy(), n)
    s = r.normal(size=len(d))
    return pd.DataFrame({"d": d, "state": np.where(r.random(len(d)) < .7, "traded", "unfilled"), "good": s, "ex": .01 * s + r.normal(0, .05, len(d)), "chance": r.random(len(d))}).assign(net=lambda x: x["ex"])


def test_an_order_is_judged_among_everybody_of_the_evening():
    z = crowd()
    r = M.rankers(z, ["good", "chance"], 5, ["good", "chance"])
    assert r["good"]["learn"]["gap"]["low"] > 0 and r["good"]["check"]["gap"]["low"] > 0 and r["chance"]["check"]["gap"]["low"] < 0 < r["chance"]["check"]["gap"]["high"]
    assert r["good"]["learn"]["filled"] == pytest.approx(.7, abs=.03)
    later = z["d"] >= "2020-01-01"                                         # what comes later in the month or after it does not move a place
    a = M.rankers(z, ["good"], 5, ["good"])["good"]["learn"]
    b = M.rankers(z.assign(good=np.where(z["d"] >= M.SPLIT, 99, z["good"])), ["good"], 5, ["good"])["good"]["learn"]
    assert later.any() and a == b


def test_a_pick_that_was_not_filled_still_takes_its_place():
    z = crowd()
    best = z["good"] >= z.groupby("d")["good"].transform("max")
    a = M.rankers(z.assign(state=np.where(best, "unfilled", "traded")), ["good"], 5, ["good"])["good"]["learn"]
    assert a["filled"] == pytest.approx(.75, abs=.01)                     # the best of four picks never trades


# 8 one set of costs
def test_costs_are_the_same_in_study_journal_and_account():
    M_, log = market(), []
    A.run(M_, A.Version("x", 5), log=log)
    s, j, q, p, fee = log[3]
    assert fee == pytest.approx(abs(q * p) * X.one_way(M_.dollars[s - 1, j], M_.swing[s - 1, j], q * p))
    z = pd.DataFrame({"f_dollars": [5e8, 5e7, 1e7, 5e8], "f_vol_21": .02, "f_si": [.01, np.nan, .2, .4], "days": 252, "side": [-1, -1, -1, 1], "net": 0.0, "ex": 0.0, "cost": 0.0})
    one = X.one_way(z["f_dollars"], z["f_vol_21"])
    assert M.recost(z)["cost"].to_numpy() == pytest.approx(2 * one + np.array([.01, .01, .05, 0])) and M.recost(z, True)["cost"].to_numpy() == pytest.approx(2 * one + np.array([.01, .10, .10, 0]))
    assert [X.WORDS[k] for k in X.availability(z["f_si"], z["f_dollars"])] == ["easy", "unknown", "unknown", "hard"]
