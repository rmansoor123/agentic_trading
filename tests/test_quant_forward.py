"""The forward test of the prediction layer: nothing written late, nothing changed, nobody lost, nothing said too early."""
import numpy as np
import pandas as pd
import pytest

from barstore.opportunity import outcomes as O
from barstore.quant import factors as Q, forward as F, model as L, waves as V
from barstore.intel import answers as A

BOOK = {"models": {str(h): {**{"ridge": [0.01] * (len(Q.INPUTS) + 1), "logit": [0.01] * (len(Q.INPUTS) + 1)}, **{k: [0.0] * (len(Q.INPUTS) + len(Q.TIDE)) + [-1.0] for k in ("rose", "move", "worst")}} for h in F.HOLDS},
        "waves": {str(h): {k: [0.0] * len(A.USED) + [-2.0] for k in ("up", "dn", "move")} for h in F.HOLDS}, "supported": {}}


def evening(n=120, seed=0):
    r, names = np.random.default_rng(seed), [f"T{i}" for i in range(n)]
    day = pd.DataFrame({k: r.normal(size=n) for k in {*Q.NEEDS, *A.P.USED, "d_20", "sector", "r_126", "hi_252", "own_63"}}, names).assign(dollars=3e8, vol_21=.02, si=.02, sector="Tech")
    own = pd.DataFrame({k: r.normal(size=n) for k in Q.OWN}, names)
    life = pd.DataFrame({k: np.zeros(n) for k in {*V.LIFE, *A.EXTRA}}, names)
    return day, own, life


def test_every_stock_is_kept_and_every_cohort_has_both_sides():
    day, own, life = evening()
    x = F.scores(day, own, life, pd.Series(0, day.index), None, "2027-01-04", BOOK)
    assert len(x) == len(day)
    life["short_up_stage"] = 1.0
    x = F.scores(day, own, life, pd.Series(0, day.index), None, "2027-01-04", BOOK)
    p = F.picks(x, "2027-01-04", BOOK)
    assert p.groupby(["score", "h", "side"]).size().max() == F.TOP and set(p["side"]) == {"buy", "short"}
    ridge = p[(p["score"] == "ridge") & (p["h"] == 21)]
    assert not set(ridge[ridge["side"] == "buy"]["ticker"]) & set(ridge[ridge["side"] == "short"]["ticker"])
    shorts = p[p["side"] == "short"]
    assert (shorts["cost_hard"] >= shorts["cost"]).all() and (shorts["available"] != "").all()


def test_an_evening_is_written_once_and_never_after_its_open():
    new = pd.DataFrame({"as_of": ["2027-01-04"], "ticker": ["A"]})
    book = F.add(None, new, "2027-01-04T23:00:00+00:00")
    assert len(F.add(book, new.assign(ticker="B"), "2027-01-05T01:00:00+00:00")) == 1
    with pytest.raises(ValueError):
        F.add(book, new.assign(as_of="2027-01-05"), "2027-01-06T15:00:00+00:00")


class Prices:
    """Ten sessions of six stocks."""
    def __init__(self, n, jump=1.0):
        self.I = [f"2027-01-{d:02d}" for d in range(4, 4 + n)]
        c = pd.DataFrame({f"T{k}": 100 * (1 + .001 * k) ** np.arange(n) for k in range(6)}, self.I)
        c.iloc[3:, 0] *= jump
        self.c = self.o = self.h = self.l = c
        self.cols, self.pos = list(c), {k: i for i, k in enumerate(c)}
        self.spy_bars = {"open": c["T1"], "close": c["T1"]}


def test_results_wait_for_the_whole_time_and_stay_as_first_written(monkeypatch):
    monkeypatch.setattr(F, "HOLDS", (5,))
    rows = pd.DataFrame({"as_of": "2027-01-04", "ticker": [f"T{i}" for i in range(6)] + ["GONE"]})
    assert F.results(Prices(5), rows, None, "x").empty
    first = F.results(Prices(8), rows, None, "2027-01-11")
    assert len(first) == 7 and first[first["ticker"] == "GONE"]["state"].item() == O.LOST and first["ret"].notna().sum() == 6
    again = F.results(Prices(9, jump=2.0), rows, first, "2027-01-12")
    pd.testing.assert_frame_equal(again, first)


def test_nothing_is_said_before_enough_evenings_are_over():
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=40)]
    p = pd.DataFrame([{"as_of": d, "score": "ridge", "h": 5, "side": "buy", "place": 1, "ticker": "A", "persona": "swing", "cost": .002, "cost_hard": .002, "available": ""} for d in days[:30]])
    res = pd.DataFrame([{"as_of": d, "ticker": "A", "h": 5, "ret": .01, "state": 0, "known_on": d} for d in days[:30]])
    bench = pd.DataFrame([{"as_of": d, "h": 5, "settled": 101, "total": .01 + 100 * .006, "complete": True, "version": 1} for d in days[:30]])      # the other hundred made .006 each
    early = F.judge(p, res, days[:20], bench[bench["as_of"] < days[15]])[0]
    assert early["over"] == 15 and "net" not in early and early["waiting"] == 15
    late = F.judge(p, res, days, bench)[0]
    assert late["over"] == 30 and late["net"] == pytest.approx(.008) and late["ex"] == pytest.approx(.002)
    lost = F.judge(p, res.assign(ret=np.where(res["as_of"] == days[0], np.nan, res["ret"])), days, bench)[0]
    assert lost["unresolved"] == 1 and lost["done"] == 29
