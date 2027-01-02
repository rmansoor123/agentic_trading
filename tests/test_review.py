"""The look back: one yardstick for all modules, causes, and where a missed move got lost."""
import numpy as np
import pandas as pd
import pytest

from barstore.registry import review as R


def world(n=80, **stocks):
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-09-01", periods=n)]
    rng = np.random.default_rng(1)
    base = {"SPY": 100 * np.cumprod(1 + rng.normal(0, .002, n))} | {f"P{i}": 50 * np.cumprod(1 + rng.normal(0, .01, n)) for i in range(6)}
    c = pd.DataFrame(base | {k: np.asarray(v, float) for k, v in stocks.items()}, index=days)
    sec = pd.DataFrame({"name": c.columns, "industry": ["" if t == "SPY" else "I" for t in c]}, index=c.columns)
    return {"open": c.shift(1).fillna(c.iloc[0]), "high": c * 1.001, "low": c * .999, "close": c, "paid": c * 1e6, "days": days, "sec": sec}


def lead(day, t="AAA", side="buy", h=5, how=R.TAKEN, module="plan", why=""):
    return {"as_of": day, "ticker": t, "side": side, "module": module, "source": "s", "h": h, "how": how, "why": why, "rank": 1}


def noisy(n=80, seed=2):
    return 20 * np.cumprod(1 + np.random.default_rng(seed).normal(0, .01, n))


def test_entry_is_the_next_open_and_costs_are_taken_off():
    a = noisy()
    W = world(AAA=a)
    x = R.outcome(pd.DataFrame([lead(W["days"][60]), lead(W["days"][60], side="short"), lead(W["days"][-1]), lead(W["days"][60], "NIX")]), W)
    move = a[65] / a[60] - 1                                                    # the open of session 61 is the close of 60 here
    assert x.ret[0] == pytest.approx(move - 2 * R.COST) and x.ret[1] == pytest.approx(-move - 2 * R.COST)
    assert x.entered[0] == W["days"][61] and x.state[0] == "over" and x.state[2] == "not entered yet" and x.state[3] == "no price"
    assert pd.isna(x.ret[2])


def test_nothing_after_the_holding_time_changes_a_result():
    a = noisy()
    b = a.copy()
    b[70:] *= 3
    one, two = (R.outcome(pd.DataFrame([lead(W["days"][60])]), W).ret[0] for W in (world(AAA=a), world(AAA=b)))
    assert one == pytest.approx(two)


def test_causes_by_hand():
    x = {"ret": -.05, "spy": .0, "industry": .01, "best": .0, "worst": -.05, "usual": .04, "gap": 0.0}
    assert R.cause(x, True, False) == R.WHY[0] and R.cause(x | {"ret": -.001}, False, False) == R.WHY[1]
    assert R.cause(x | {"gap": .06}, False, False) == R.WHY[2] and R.cause(x, False, True) == R.WHY[5]
    assert R.cause(x | {"industry": -.06}, False, False) == R.WHY[3] and R.cause(x | {"best": .05}, False, False) == R.WHY[4]
    assert R.cause(x | {"worst": -.09}, False, False) == R.WHY[6] and R.cause(x, False, False) == R.WHY[7]


@pytest.mark.parametrize("rows, where", [
    ([], R.WHERE[1]), ([dict(how=R.TAKEN)], R.WHERE[6]), ([dict(how=R.SEEN, side="short")], R.WHERE[1]), ([dict(how=R.REJECTED_, why="the rule is rejected")], R.WHERE[2]),
    ([dict(how=R.LOW, why="not among")], R.WHERE[3]), ([dict(how=R.WAITING)], R.WHERE[4]), ([dict(how=R.REJECTED_), dict(how=R.TAKEN)], R.WHERE[6])])
def test_where_a_move_got_lost(rows, where):
    a = noisy()
    a[75:] *= 1.5
    W = world(AAA=a)
    at = W["days"][-6]
    z = pd.DataFrame([lead(at, "P1", module="board")] + [lead(at) | r for r in rows])
    m = [r for r in R.missed(z, W, W["days"][-1]) if r["ticker"] == "AAA" and r["h"] == 5]
    assert len(m) == 1 and m[0]["where"] == where and m[0]["side"] == "buy"


def test_nobody_wrote_then_is_not_a_miss():
    a = noisy()
    a[75:] *= 1.5
    W = world(AAA=a)
    m = R.missed(pd.DataFrame([lead(W["days"][-1])]), W, W["days"][-1])
    assert {r["where"] for r in m if r["ticker"] == "AAA"} == {R.WHERE[7]}


def test_reasons_are_read_from_the_logs():
    assert R._what("waiting: turned up") == R.WAITING and R._what("not among the 5 most traded") == R.LOW and R._what("the rule is rejected") == R.REJECTED_


def test_a_lead_counts_once_a_module():
    W = world(AAA=noisy())
    x = R.outcome(pd.DataFrame([lead(W["days"][60]), lead(W["days"][60]) | {"source": "other"}]), W)
    assert R.table(x)[0]["leads"] == 1
