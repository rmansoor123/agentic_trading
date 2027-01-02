"""Phase 5.1: one test or more for every repair (docs/research/2027-01-01-phase-5-1-and-6-rules.md, part A). Each fails on the code before it."""
import numpy as np
import pandas as pd
import pytest

from barstore.book import account as B
from barstore.opportunity import outcomes as O, store
from barstore.quant import forward as F, waves as V
from test_quant_forward import BOOK, evening

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=90)]


class Prices:
    """n sessions of 30 quiet stocks; `gap`: stock T0 has no price on these sessions."""
    def __init__(self, n, gap=(), doubt=None, lost=()):
        self.I = DAYS[:n]
        c = pd.DataFrame({f"T{k}": 50.0 + k + .1 * np.arange(n) for k in range(30)}, self.I)
        c.iloc[[g for g in gap if g < n], 0] = np.nan
        self.c = self.o = self.h = self.l = c
        self.cols, self.pos = list(c), {k: i for i, k in enumerate(c)}
        self.spy_bars = {"open": c["T1"], "close": c["T1"]}
        self.lost = np.array([k in lost for k in self.cols])
        m = np.zeros((n + 1, 30), int)
        if doubt is not None:
            m[doubt + 1:, 0] = 1
        self.doubted = m


ROWS = pd.DataFrame({"as_of": DAYS[0], "ticker": [f"T{i}" for i in range(30)]})
row = lambda r, h=5, t="T0": r[(r["ticker"] == t) & (r["h"] == h)]


# 1 what cannot be believed is not a trade
def test_a_doubtful_price_gives_no_return_in_the_forward_test():
    r = F.results(Prices(8, doubt=4), ROWS, None, "x")
    assert row(r)["state"].item() == O.DOUBT and np.isnan(row(r)["ret"].item())
    assert row(r, t="T1")["ret"].notna().all()


def test_the_judge_does_not_count_a_doubtful_return_even_if_a_file_holds_one():
    p = pd.DataFrame([{"as_of": d, "score": "ridge", "h": 5, "side": "buy", "place": 1, "ticker": "A", "persona": "swing", "cost": 0.0, "cost_hard": 0.0, "available": ""} for d in DAYS[:30]])
    res = pd.DataFrame([{"as_of": d, "ticker": "A", "h": 5, "ret": 9.0 if i == 0 else .01, "state": O.DOUBT if i == 0 else O.OK, "known_on": d} for i, d in enumerate(DAYS[:30])])
    r = F.judge(p, res, DAYS, pd.DataFrame([{"as_of": d, "h": 5, "settled": 30, "total": .3, "complete": True, "version": 1} for d in DAYS[:30]]))[0]
    assert r["done"] == 29 and r["unresolved"] == 1 and r["net"] == pytest.approx(.01)


def test_the_database_gives_no_return_it_does_not_trust(tmp_path):
    for d in ("features", "outcomes"):
        (tmp_path / d).mkdir()
    k = {"sid": ["A.1", "B.1"], "date": ["2020-01-02"] * 2}
    pd.DataFrame({**k, "ticker": ["A", "B"], "sector": "x", "industry": "y"}).to_parquet(tmp_path / "features/2020.parquet")
    pd.DataFrame({**k, "ret_5": [.1, 5.0], "avg_5": [.1, 5.0], "up_10": [1, 2], "state_5": [O.OK, O.DOUBT]}).to_parquet(tmp_path / "outcomes/2020.parquet")
    z = store.read(tmp_path, outcomes=["ret_5", "avg_5", "up_10"])
    assert z["ret_5"].notna().tolist() == [True, False] and z["avg_5"].notna().tolist() == [True, False] and z["up_10"].tolist() == [1, 2] and "state_5" not in z
    assert store.read(tmp_path, outcomes=["ret_5"], raw=True)["ret_5"].notna().all()


# 2 each stock settles by itself
def test_one_late_stock_keeps_its_evening_open_until_it_is_settled():
    r = F.results(Prices(7, gap=(5, 6)), ROWS, None, "a")                # no price on the last day, and the next one is not there yet
    assert row(r).empty and len(row(r, t="T1")) == 1
    assert F.unsettled(ROWS, r) == [DAYS[0]]
    r2 = F.results(Prices(9, gap=(5, 6)), ROWS, r, "b")
    assert row(r2)["state"].item() == O.HALT and row(r2)["ret"].notna().all() and row(r2)["known_on"].item() == "b"
    assert row(r2, t="T1")["known_on"].item() == "a"
    everything = F.results(Prices(80), ROWS, None, "c")
    assert F.unsettled(ROWS, everything) == []


def test_an_unresolved_result_is_asked_again_and_the_old_line_stays():
    r = F.results(Prices(30, gap=range(4, 30), lost=("T0",)), ROWS, None, "a")
    assert row(r)["state"].item() == O.LOST and F.unsettled(ROWS, r) == [DAYS[0]]
    r2 = F.results(Prices(31, gap=range(4, 31)), ROWS, r, "b")                # now proven that the company left
    assert row(r2)["state"].tolist() == [O.LOST, O.ENDED] and row(r2)["version"].tolist() == [1, 2]
    assert row(F.latest(r2))["state"].item() == O.ENDED
    pd.testing.assert_frame_equal(r2.iloc[:len(r)], r)


# 3 a stock found upwards is never sold short
def market(up, dn=None, n=6, days=40, **k):
    px = np.full((days, n + 1), 50.0)
    wide = lambda v: np.tile(np.asarray(v, "float32"), (days, 1))
    base = dict(open=px, close=px.copy(), raw=px, dollars=np.full(px.shape, 1e9), swing=np.full(px.shape, .02), short=np.full(px.shape, .01), settle=np.full(n + 1, days), score=wide(up), sector=np.zeros(n, int), beta=np.ones((days, n), "float32"))
    return B.Market(np.array(DAYS[:days]), np.array([*"ABCDEF"[:n], "SPY"], object), **{**base, **k}, down=None if dn is None else wide(dn))


N = np.nan


def test_a_market_with_only_rising_candidates_has_no_shorts():
    d = B.run(market([.5, .4, .3, .2, N, N], [N] * 6), B.Version("w", parts=5, names=10, least=1, distinct=True))
    assert d["shorts"].max() == 0 and d["longs"].iloc[-1] == 4
    d = B.run(market([.5, .4, N, N, N, N], [N, .9, .3, N, N, N]), B.Version("w", parts=5, names=10, least=1, distinct=True))
    assert d["longs"].iloc[-1] == 1 and d["shorts"].iloc[-1] == 1                # B qualified both ways and is in neither


def test_places_nobody_qualifies_for_stay_cash():
    d = B.run(market([.5, N, N, N, N, N], [N] * 6), B.Version("w", every=5, names=10), times=0.0)
    assert d["long"].iloc[-1] / d["equity"].iloc[-1] == pytest.approx(.1, abs=.01)


def test_the_forward_account_gives_waves_two_orders():
    s = pd.DataFrame({"wave_21_buy": [.1, N], "wave_21_short": [N, .2], "ridge_21": [1.0, 2.0]})
    up, dn = F.two_scores(s, "wave", 21)
    assert up.isna().tolist() == [False, True] and dn.isna().tolist() == [True, False]
    assert F.two_scores(s, "ridge", 21)[1] is None


# 4 and 5 the models and horizons that were studied are the ones followed
def test_the_logistic_model_is_followed_at_every_horizon():
    c = F.cohorts({"waves": {str(h): 0 for h in (5, 10, 21, 42, 63)}})
    for h in (5, 10, 21, 42, 63):
        assert {("logit", h, 1), ("ridge", h, -1), ("wave", h, 1)} <= set(c)
    assert set(V.TARGET) == set(V.AGAINST) == set(F.HOLDS) == {5, 10, 21, 42, 63}


# 6 limits
def test_limits_hold_at_the_decision_and_after_a_gap():
    L = B.Limits()
    m = market([6, 5, 4, 3, 2, 1], sector=np.zeros(6, int), group=np.array([0, 0, 0, 1, 1, 1]))
    d = B.run(m, B.Version("x", every=1, names=2, limits=L), times=0.0)
    assert d["largest"].max() <= L.name + 1e-9 and d["long"].iloc[-1] > 0
    px = np.full((40, 7), 50.0)
    px[1:, :3] = 75.0                                                     # the stocks open half as high again as at the decision
    d = B.run(market([6, 5, 4, 3, 2, 1], open=px, close=px.copy(), raw=px, group=np.array([0, 0, 0, 1, 1, 1])), B.Version("x", every=30, names=2, both=False, limits=L), times=0.0)
    assert d["largest"].max() <= L.name + 1e-9


def test_a_sector_and_the_net_are_limited():
    money, L = np.array([4.0, 4, 4, 4, 4, 4, 4, 4, -1]), B.Limits()
    w = money * B.within(money, np.zeros(9, int), 100.0, L, True)
    assert np.abs(w).sum() == pytest.approx(25.0)
    w = money * 10 * B.within(money * 10, np.arange(9), 1000.0, L, True)
    assert w[w > 0].sum() - 10 == pytest.approx(300.0, abs=1) or w[w > 0].sum() + w[w < 0].sum() <= 300.0 + 1e-6


def test_thin_stocks_and_crowded_shorts_are_left_out():
    thin = np.full((40, 7), 1e9)
    thin[:, 0] = 5e6
    short = np.full((40, 7), .01)
    short[:, 5] = .40
    log = []
    B.run(market([6, 5, 4, 3, 2, 1], dollars=thin, short=short), B.Version("x", every=5, names=2, limits=B.Limits()), log=log)
    names = {k for _, k, *_ in log}
    assert 0 not in names and 5 not in names and names


# 7 what was written before the open stays; what is worked out later is told apart
def test_an_account_keeps_the_equity_first_written():
    a = pd.Series([100.0, 101.0], DAYS[:2])
    log, moved = F.first_written(None, {"x": a}, "t1", "v1")
    log, moved = F.first_written(log, {"x": pd.Series([100.0, 90.0, 91.0], DAYS[:3])}, "t2", "v2")
    assert moved == 1 and log["equity"].tolist() == [100.0, 101.0, 91.0] and log["code"].tolist() == ["v1", "v1", "v2"]


def test_a_cohort_may_join_before_the_open_and_never_after():
    a = pd.DataFrame({"as_of": [DAYS[0]], "score": ["ridge"], "h": [5], "side": ["buy"], "ticker": ["A"]})
    book = F.add(None, a, "2027-01-04T23:00:00+00:00")
    assert len(F.add(book, a.assign(score="logit"), "2027-01-05T01:00:00+00:00")) == 2
    assert len(F.add(book, a.assign(ticker="B"), "2027-01-05T01:00:00+00:00")) == 1
    with pytest.raises(ValueError):
        F.add(book, a.assign(score="logit"), "2027-01-05T15:00:00+00:00")


# 8 one rule for the study and the evening
def test_the_upper_forty_percent_is_the_same_in_the_study_and_at_night():
    from barstore.quant import study as Y
    x = np.random.default_rng(0).random(305)
    D = Y.Days(np.array(["d"] * 305))
    was = D.rank(x, np.ones(305, bool)) / 305 + .5
    np.testing.assert_allclose(V.place(x), was)
    day, own, life = evening(305)
    life["short_up_stage"] = 1.0
    day = day.assign(d_20=0.0)
    got = F.scores(day, own, life, pd.Series(0, day.index), None, DAYS[0], {**BOOK, "waves": {"21": {"up": BOOK["waves"]["21"]["up"], "dn": BOOK["waves"]["21"]["dn"], "move": np.random.default_rng(1).normal(size=len(BOOK["waves"]["21"]["move"])).tolist()}}})
    from barstore.intel import answers as A
    from barstore.quant import model as L
    w = np.random.default_rng(1).normal(size=len(BOOK["waves"]["21"]["move"]))
    move = L.say(A.design(day.join(life).assign(date="x")), w, True)
    np.testing.assert_array_equal(got["wave_21_buy"].notna().to_numpy(), V.place(move) >= V.POTENTIAL)
