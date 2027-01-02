"""The risk of an account from numbers that can be worked out by hand."""
import numpy as np
import pandas as pd
import pytest

from barstore.trade import desk as DK, risk as K

T = 300


@pytest.fixture(scope="module")
def world():
    g = np.random.default_rng(1)
    m = g.normal(0, .01, T)
    own = g.normal(0, .01, (T, 4))
    r = np.column_stack([2 * m, m, m + own[:, 0], own[:, 1], own[:, 2]])
    c = pd.DataFrame(100 * np.cumprod(1 + r, 0), columns=["TWO", "ONE", "MIX", "X", "Y"], index=pd.bdate_range("2025-01-01", periods=T).strftime("%Y-%m-%d"))
    return c, pd.Series(50 * np.cumprod(1 + m), c.index)


FACTS = pd.DataFrame({"sector": ["A", "A", "B", "B", "C"], "industry": ["a", "a", "b", "c", "d"], "dollars": 1e9, "vol_21": .01, "report": [3, np.nan, 20, np.nan, np.nan]}, ["TWO", "ONE", "MIX", "X", "Y"])


def pos(**v):
    return K.positions(pd.DataFrame({"ticker": list(v), "side": "buy", "value": [float(x) for x in v.values()], "kind": ""}), pd.DataFrame(), FACTS)


def test_beta_is_drawn_to_one(world):
    _, _, b = K.moves(*world)
    assert b["TWO"] == pytest.approx(2 * 2 / 3 + 1 / 3, abs=.01) and b["ONE"] == pytest.approx(1, abs=.01) and abs(b["X"] - 1 / 3) < .12


def test_held_and_asked_for_are_one_position_and_sides_have_signs():
    held = pd.DataFrame({"ticker": ["ONE", "X"], "side": ["buy", "short"], "value": [1000.0, -500.0], "kind": ["", "stale"]})
    x = K.positions(held, pd.DataFrame({"ticker": ["ONE", "Y"], "side": ["buy", "short"], "shares": [10, 5], "price": [50.0, 20.0]}), FACTS).set_index("ticker")
    assert x["value"].to_dict() == {"ONE": 1500, "X": -500, "Y": -100} and x["waiting"].to_dict() == {"ONE": 500, "X": 0, "Y": -100}


def test_the_numbers_of_an_account(world):
    r, m, b = K.moves(*world)
    k = K.look(pos(ONE=30_000, TWO=20_000, X=-10_000), 100_000, r, m, b)
    assert (k["gross"], k["net"], k["bought"], k["sold_short"], k["cash"]) == (.6, .4, .5, -.1, .5)
    assert k["sectors"] == [["A", .5], ["B", .1]] and k["reports"] == 1 and k["largest"] == .3
    assert k["beta"] == pytest.approx(.3 * b["ONE"] + .2 * b["TWO"] - .1 * b["X"], abs=1e-3)
    s = {x["what"]: x["result"] for x in k["stress"]}
    assert s["S&P 500 falls 10%"] == pytest.approx(-.1 * k["beta"], abs=1e-4) and s["A loses 15% against the market"] == pytest.approx(-.075) and s["Every short rises 25%"] == pytest.approx(-.025)
    assert sum(x["share"] for x in k["drives"]) == pytest.approx(1, abs=.01)


def test_alike_stocks_are_few_bets(world):
    r, m, b = K.moves(*world)
    same, apart = K.look(pos(ONE=10_000, TWO=10_000), 50_000, r, m, b), K.look(pos(X=10_000, Y=10_000), 50_000, r, m, b)
    assert same["bets"] < 1.2 and apart["bets"] > 1.8 and same["alike"] > .75 and abs(apart["alike"]) < .2
    hedged = K.look(pos(TWO=10_000, ONE=-20_000), 50_000, r, m, b)
    assert hedged["volatility"] < .5 * same["volatility"]


def test_old_sell_offs_use_the_beta_where_a_stock_was_not_there(world):
    r, m, b = K.moves(*world)
    past = pd.DataFrame({n: {"SPY": -.2, "ONE": -.5, "X": np.nan} for n in K.SELLOFFS}).astype(float)
    k = K.look(pos(ONE=50_000, X=50_000), 100_000, r, m, b, past)
    assert k["replay"][0]["result"] == pytest.approx(-.25 - .5 * .2 * b["X"], abs=1e-4) and k["replay"][0]["known"] == .5


def test_what_does_not_fit_says_why(world):
    r, m, b = K.moves(*world)
    x = pos(ONE=24_000, MIX=5_000)
    now = K.look(x, 100_000, r, m, b)
    f = lambda t, side=1, v=2_000, sec="C": K.fit(t, side, v, sec, .01, x, 100_000, r, b, now)
    assert f("Y")["suits"] and not f("ONE")["suits"] and "already" in f("ONE")["why"][0]
    assert "26% of the account" in f("TWO", sec="A")["why"][0]
    assert f("TWO", -1, sec="C")["adds"] < 0 < f("TWO", sec="C")["adds"]
    big = pos(TWO=90_000)
    assert any("times the market" in w for w in K.fit("ONE", 1, 9_000, "C", .01, big, 100_000, r, b, K.look(big, 100_000, r, m, b))["why"])
    empty = K.fit("ONE", 1, 2_000, "A", .01, pos(ONE=1).iloc[:0], 100_000, r, b, K.look(pos(ONE=1).iloc[:0], 100_000, r, m, b))
    assert empty["suits"] and empty["beta"] == pytest.approx(.02, abs=.001)


def test_the_result_of_an_account_adds_up(world):
    c, spy = world
    _, _, b = K.moves(c, spy)
    d, sec = list(c.index[-3:]), pd.Series({"ONE": "A", "TWO": "A", "MIX": "B", "X": "B", "Y": "C"})
    gain = [10_000 * (c["ONE"].iloc[i] / c["ONE"].iloc[i - 1] - 1) for i in (-2, -1)]
    eq = pd.DataFrame({"session": d, "known_on": d, "equity": [100_000, 100_000 + gain[0] - 7, 100_000 + sum(gain) - 7 - 3 + 50], "fees": [0, 7, 7], "borrowed": [0, 0, 3]})
    held = pd.DataFrame({"known_on": d[:2], "ticker": "ONE", "value": 10_000.0})
    x = K.explain(eq, held, c, spy, b, sec)
    assert x["costs"] == -7 and x["borrowing"] == -3 and x["trades"] == pytest.approx(50, abs=.01)
    assert sum(x[k] for k in ("market", "sector", "stock", "trades", "costs", "borrowing")) == pytest.approx(x["all"], abs=.02)
    assert x["market"] + x["sector"] + x["stock"] == pytest.approx(sum(gain), abs=.02)
    assert K.explain(eq.iloc[:1], held, c, spy, b, sec) is None


def test_five_questions_are_five_answers(world):
    r, m, b = K.moves(*world)
    x = pos(ONE=2_000)
    desk = {"r": r, "beta": b, "buy": {"equity": 100_000, "x": x, "risk": K.look(x, 100_000, r, m, b)}}
    e = {"strategy": "s", "proven": False, "early": {"n": 500, "net": .01, "ex": .01}, "late": {"n": 500, "net": .01, "ex": -.01}}
    row = {"ticker": "Y", "side": "buy", "class": "paper", "ready": "ready", "id": "i"}
    q = DK.questions(row, e, [{"ok": True}, {"ok": False}], desk, FACTS, {("buy", "i"): {"what": "decided"}}, False, False, None, 60)
    a = {k: v["ok"] for k, v in q["answers"].items()}
    assert a == {"setup": True, "history": False, "paper": True, "portfolio": True, "proven": False} and "luck" in q["answers"]["history"]["text"] and "less than the average stock" in q["answers"]["history"]["text"] and q["fit"]["book"]["what"] == "decided"
    q = DK.questions({**row, "ticker": "ONE", "ready": "too extended"}, None, [], desk, FACTS, {}, False, True, {"over": 1}, 60)
    assert q["answers"]["paper"]["ok"] is False and "doubtful" in q["answers"]["paper"]["text"] and q["answers"]["history"]["ok"] is None and q["fit"]["held"] and q["fit"]["suits"]
    assert DK.questions({**row, "side": "short"}, e, [], desk, FACTS, {}, True, False, None, 60)["answers"]["portfolio"]["ok"] is None
