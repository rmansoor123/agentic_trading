"""The Daily Book as an account (barstore/book/account.py)."""
import numpy as np
import pandas as pd
import pytest

from barstore.book import account as A, construct as C


def market(T=60, N=40, seed=0, dollars=1e9, flat=False):
    r = np.random.default_rng(seed)
    step = np.ones((T, N + 1)) if flat else 1 + r.normal(0, .01, (T, N + 1))
    c = 50 * np.cumprod(step, 0)
    o = np.vstack([c[:1], c[:-1]])
    days = pd.bdate_range("2024-01-01", periods=T).strftime("%Y-%m-%d").to_numpy()
    return A.Market(days, np.array([f"N{i}" for i in range(N)] + ["SPY"], object), o, c, c.copy(), np.full((T, N + 1), dollars), np.full((T, N + 1), .01), np.full((T, N + 1), np.nan), np.full(N + 1, T),
                    r.normal(size=(T, N)).astype("float32"), np.arange(N) % 4, np.ones((T, N), "float32"))


def test_the_same_names_as_the_daily_book():
    r = np.random.default_rng(1)
    for _ in range(5):
        x, sec = r.normal(size=300), r.integers(0, 7, 300)
        df = pd.DataFrame({"date": "d", "ticker": [f"{i:03d}" for i in range(300)], "score": x, "sector": [str(s) for s in sec], "beta": 1.0})
        pos = C.sector_neutral(df, 60)
        a, b = A.choose(x, sec, 60)
        assert {f"{i:03d}" for i in a} == set(pos.loc[pos["side"] == "long", "ticker"]) and {f"{i:03d}" for i in b} == set(pos.loc[pos["side"] == "short", "ticker"])


def test_cash_and_holdings_always_add_up_and_every_order_is_paid():
    M, log = market(), []
    d = A.run(M, A.Version("x", 5), log=log)
    units, cash = np.zeros(41), 200_000.0
    by = pd.DataFrame(log, columns=["s", "j", "q", "p", "fee"])
    for s, row in zip(d["s"], d.itertuples()):
        g = by[by["s"] == s]
        np.add.at(units, g["j"].to_numpy(), g["q"].to_numpy())
        cash -= (g["q"] * g["p"] + g["fee"]).sum() + row.borrowed
        assert row.cash == pytest.approx(cash) and row.equity == pytest.approx(cash + (units * M.close[s]).sum())
    gross = (d["long"] - d["short"] + d["hedge"].abs()) / d["equity"]
    assert gross.max() < A.GROSS * 1.1 and np.nanmax(d["filled_gross"]) <= A.GROSS + 1e-9 and (by["fee"] > 0).all()


def test_nothing_is_traded_before_the_next_open_and_the_future_changes_nothing():
    M = market()
    d = A.run(M, A.Version("x"))
    assert d["traded"].iloc[0] == 0 and d["traded"].iloc[1] > 0
    import dataclasses
    other = dataclasses.replace(M, close=M.close.copy(), open=M.open.copy(), score=M.score.copy())
    other.close[41:], other.open[41:], other.score[41:] = 1.0, 1.0, 0.5
    pd.testing.assert_frame_equal(d.iloc[:41], A.run(other, A.Version("x")).iloc[:41])


def test_still_prices_lose_exactly_the_costs():
    M = market(flat=True)
    d = A.run(M, A.Version("x"))
    assert d["equity"].iloc[-1] == pytest.approx(200_000 - d["fees"].sum() - d["borrowed"].sum())
    assert A.run(M, A.Version("x"), times=0)["equity"].iloc[-1] == pytest.approx(200_000)


def test_keeping_names_and_trading_less_often_lower_turnover():
    M = market(T=120)
    t = {v.name: A.run(M, v)["traded"].sum() for v in (A.Version("day"), A.Version("week", 5), A.Version("day kept", 1, True), A.Version("fifth", parts=5))}
    assert t["week"] < t["day"] and t["day kept"] < t["day"] and t["fifth"] < t["day"]


def test_a_large_order_is_spread_over_days_and_a_halted_stock_waits():
    M = market(dollars=2e5)
    d = A.run(M, A.Version("x", 30))
    assert d["waiting"].iloc[1] > 0 and d["orders"].iloc[2] > 0                      # 1% of $200,000 a day is $2,000
    M = market()
    M.open[1, :] = np.nan
    d = A.run(M, A.Version("x", 30))
    assert d["traded"].iloc[1] == 0 and d["waiting"].iloc[1] > 0 and d["traded"].iloc[2] > 0


def test_a_company_that_leaves_is_settled_at_its_last_price():
    M = market(flat=True)
    M.open[21:, :20] = np.nan
    M.settle[:20] = 30
    M.score[21:, :20] = np.nan
    d = A.run(M, A.Version("x", 40), times=0)
    assert d["equity"].iloc[-1] == pytest.approx(200_000) and d["longs"].iloc[29] == d["longs"].iloc[10] > d["longs"].iloc[30]


def test_buys_only_never_borrows():
    M = market()
    d = A.run(M, A.Version("x", 5, both=False))
    assert (d["short"] == 0).all() and (d["hedge"] == 0).all() and d["borrowed"].sum() == 0 and d["cash"].min() >= -1e-6


def test_a_stock_that_lists_later_does_not_spoil_the_account():
    M = market()
    M.open[:30, 3] = M.close[:30, 3] = M.raw[:30, 3] = np.nan
    M.score[:31, 3] = np.nan
    d = A.run(M, A.Version("x", 5))
    assert np.isfinite(d["equity"]).all() and d["longs"].iloc[5:].min() > 0


def test_a_stock_whose_trading_is_unknown_is_not_bought_and_breaks_nothing():
    M = market()
    M.dollars[:, :5] = np.nan
    log = []
    d = A.run(M, A.Version("x", 5), log=log)
    assert np.isfinite(d["equity"]).all() and not any(j < 5 and q for _, j, q, _, _ in log)
