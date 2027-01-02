"""Phase 6.1: one test or more for every fault of the audit (docs/research/2027-01-01-phase-6-1-and-7-rules.md, part A). Each fails on the code before it. Endings of trades: tests/test_trade_follow.py."""
import inspect

import numpy as np
import pandas as pd
import pytest

from barstore.alpha import board as B
from barstore.book import account as A
from barstore.opportunity import outcomes as O
from barstore.quant import forward as F
from barstore.trade import qualify as Q
from test_phase51 import DAYS, ROWS, Prices


# 1 nobody knew on the day when a company would later report
def test_no_class_of_the_past_or_of_tonight_reads_a_report_date():
    assert list(inspect.signature(B.candidate).parameters) == ["z", "side"] and "report" not in " ".join(inspect.signature(Q.rows).parameters)


# 2 the average stock
def bench(D, res, old=None, today="x"):
    return F.benchmark(ROWS, res, old, list(D.I), today)


def test_a_partly_settled_evening_is_not_an_evaluated_one():
    D = Prices(7, gap=(5, 6))                                            # T0 did not trade on the last day and has not traded since
    res = F.results(D, ROWS, None, "a")
    b = bench(D, res)
    b5 = b[b["h"] == 5].iloc[0]
    assert b5["universe"] == 30 and b5["settled"] == 29 and b5["waiting"] == 1 and not b5["complete"]
    p = pd.DataFrame([{"as_of": DAYS[0], "score": "x", "h": 5, "side": "buy", "ticker": "T3", "cost": 0.0, "cost_hard": 0.0}])
    j = F.judge(p, res, list(D.I), b)[0]
    assert j["over"] == 0 and j["partly"] == 1 and j["done"] == 0
    D2 = Prices(9, gap=(5, 6))
    res2 = F.results(D2, ROWS, res, "b")
    b2 = bench(D2, res2, b, "b")
    x = b2[b2["h"] == 5]
    assert x["version"].tolist() == [1, 2] and x["settled"].tolist() == [29, 30] and x["complete"].tolist() == [False, True]
    pd.testing.assert_frame_equal(b2.iloc[:len(b)], b)                    # the first answer stays as it was written
    assert F.judge(p, res2, list(D2.I), b2)[0]["over"] == 1


def test_every_stock_of_an_evening_is_measured_against_the_same_others():
    D = Prices(9, gap=(5, 6))
    early = F.results(Prices(7, gap=(5, 6)), ROWS, None, "a")
    late = F.results(D, ROWS, early, "b")
    b = bench(D, late, bench(Prices(7, gap=(5, 6)), early))
    x = F.ahead(F.latest(late)[lambda q: q["h"] == 5][["as_of", "ticker", "h", "ret", "state"]], b).set_index("ticker")
    r = x["ret"]
    for t in ("T0", "T7"):
        assert x.loc[t, "avg"] == pytest.approx(r[t] - r.drop(t).mean(), abs=1e-7)


def test_a_stock_nobody_can_settle_closes_the_evening_late_and_is_counted():
    res = F.results(Prices(20, gap=range(4, 20), lost=("T0",)), ROWS, None, "a")
    b = bench(Prices(20), res)
    b5 = b[b["h"] == 5].iloc[0]
    assert b5["unresolved"] == 1 and not b5["complete"]
    later = bench(Prices(28), res, b)
    b5 = F.bench_now(later)[lambda q: q["h"] == 5].iloc[0]
    assert b5["complete"] and b5["unresolved"] == 1 and b5["settled"] == 29
    assert F.ahead(pd.DataFrame({"as_of": [DAYS[0]], "h": [5], "ret": [.1], "state": [O.OK]}), b)["avg"].isna().all()


# 4 exposure at the fill
def market(n=60, days=40, open_=None, close=None, dollars=None):
    px = np.full((days, n + 1), 50.0)
    return A.Market(np.array(DAYS[:days]), np.array([*[f"s{i}" for i in range(n)], "SPY"], object), px.copy() if open_ is None else open_, px.copy() if close is None else close, px if close is None else close,
                    np.full(px.shape, 1e9) if dollars is None else dollars, np.full(px.shape, .02), np.full(px.shape, .01), np.full(n + 1, days), np.tile(np.arange(n, 0, -1.0).astype("float32"), (days, 1)), np.zeros(n, int), np.ones((days, n), "float32"), group=np.arange(n))


L = A.Limits()


@pytest.mark.parametrize("what", ["shorts do not open", "shorts hardly trade", "gaps up", "gaps apart"])
@pytest.mark.parametrize("times", [0.0, 1.0, 5.0])
def test_net_exposure_holds_at_the_fill_whatever_the_open_does(what, times):
    o, v = np.full((40, 61), 50.0), np.full((40, 61), 1e9)
    if what == "shorts do not open":
        o[1, 30:60] = np.nan
    elif what == "shorts hardly trade":
        v[:, 30:60] = 21e6
        v[0, 30:60] = 1e5
    elif what == "gaps up":
        o[1, :30] = 90.0
    else:
        o[1, :30], o[1, 30:60] = 70.0, 30.0
    c = np.where(np.isnan(o), 50.0, o)
    d = A.run(market(open_=o, close=c, dollars=v), A.Version("x", every=5, names=30, limits=L), times=times, last=1)
    assert abs(d["net"].iloc[1]) <= L.net + 1e-6
    assert d["over"].iloc[1] <= 1 + 1e-6


def test_random_markets_never_pass_a_limit_by_an_order():
    r = np.random.default_rng(1)
    for seed in range(6):
        c = 50 * np.exp(np.cumsum(r.normal(0, .03, (40, 61)), 0))
        o = c * np.exp(r.normal(0, .03, c.shape))
        o[r.random(c.shape) < .1] = np.nan
        m = market(open_=o, close=c, dollars=np.exp(r.uniform(np.log(5e6), np.log(1e9), c.shape)))
        log = []
        d = A.run(m, A.Version("x", every=3, names=30, limits=L), log=log, equity=5e6)
        units, x = np.zeros(61), pd.DataFrame(log, columns=["s", "k", "u", "px", "fee"])
        for s in range(1, 40):
            q = x[x["s"] == s]
            px, eq = np.where(np.isfinite(o[s]), o[s], c[s - 1]), d["equity"].iloc[s]
            before = units * px
            units[q["k"]] += q["u"]
            after = units * px
            grew = np.abs(after[:60]) > np.abs(before[:60]) + 1                       # only what an order made larger must fit
            lim = np.where(after[:60] > 0, L.name, L.short)
            assert (np.abs(after[:60])[grew] <= (lim * eq * 1.06)[grew]).all()           # equity is measured at the close, the limit at the open
            if grew.any() and abs(after[:60].sum()) > L.net * eq * 1.06:
                covers = before[:60][~grew].sum() - after[:60][~grew].sum()
                assert abs(after[:60].sum()) <= max(abs(before[:60].sum() - covers), L.net * eq) + 1


def test_a_breach_by_prices_is_counted_and_cut_back_when_the_stock_can_be_sold():
    c = np.full((40, 61), 50.0)
    c[3:, 0] = 100.0                                                       # one holding doubles
    o = c.copy()
    o[4:6, 0] = np.nan                                                     # and cannot be sold for two sessions
    d = A.run(market(open_=o, close=c), A.Version("x", every=30, names=30, both=False, limits=L), times=0.0)
    assert d["breach"].iloc[3] == "name" and d["relief"].iloc[3] and d["largest"].iloc[5] > L.name * 1.5
    assert d["largest"].iloc[7] <= L.name + 1e-3 and not d["relief"].iloc[8]


# 6 one door for the past and for tonight
def test_history_and_evening_take_the_same_stocks():
    import test_board_evening as T
    r = np.random.default_rng(0)
    days = []
    for k in range(4):
        z = T.evening(80, **{f"{e}_dir": r.uniform(-.5, .5, 80) for e in B.NAMES}, r_126=r.normal(size=80), r_5=r.normal(size=80), d_50=r.normal(size=80), turn_gain=r.normal(size=80), si=r.uniform(0, .5, 80), r_1=r.normal(0, .04, 80))
        days.append(z.reset_index(drop=True))
    sw = np.full(80, .02)
    whole = Q.rows(pd.concat(days, ignore_index=True), np.tile(sw, 4), np.repeat(np.arange(4), 80))
    for k in range(4):
        a = Q.rows(days[k], sw).sort_values(["side", "kind", "h", "i"], ignore_index=True)
        b = whole[whole["i"] // 80 == k].assign(i=lambda q: q["i"] % 80).sort_values(["side", "kind", "h", "i"], ignore_index=True)
        pd.testing.assert_frame_equal(a, b)
    assert len(whole) and whole["open"].any() and not whole["open"].all()
