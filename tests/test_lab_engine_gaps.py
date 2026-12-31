"""Faults the user found in the first version of the engine (2026-12-30). Each test failed on that version."""
import numpy as np
import pandas as pd
import pytest

from barstore.lab import engine as E
from test_lab_engine import FLAT, bars, market, signals


def test_the_account_never_spends_cash_it_does_not_have():
    w = market(days=600, stocks=40, seed=3); s = signals(w["close"].shape, 0.08, 2)
    p = E.portfolio(E.simulate(w, s, 1, out=E.Exit(days=15)), w, 1, slots=8)
    assert p["cash"].min() >= -1e-9 and p["invested"].max() <= 1 + 1e-9


def test_a_short_account_never_opens_more_than_it_is_worth():
    w = market(days=600, stocks=40, seed=3); s = signals(w["close"].shape, 0.08, 2)
    p = E.portfolio(E.simulate(w, s, -1, out=E.Exit(days=15)), w, -1, slots=8)
    assert p["opened_to"].max() <= 1 + 1e-9


def test_an_open_beyond_the_target_fills_there_even_if_the_stop_is_touched_later():
    w, s = bars([FLAT, [110, 111, 90, 95], FLAT, FLAT, FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=3, stop=2, target=2), cost=0)
    assert (z["got"][0], z["how"][0]) == (110, "target")
    w, s = bars([FLAT, [90, 111, 89, 95], FLAT, FLAT, FLAT]); z = E.simulate(w, s, -1, out=E.Exit(days=3, stop=2, target=2), cost=0)
    assert (z["got"][0], z["how"][0]) == (90, "target")


def test_an_order_that_opens_past_its_stop_is_a_trade_with_a_cost_not_a_trade_that_never_was():
    w, s = bars([[94, 96, 93, 95], FLAT, FLAT, FLAT, FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=3, stop_at=np.full(s.shape, 97.0)), cost=.001)
    assert len(z) == 1 and z["how"][0] == "stop" and z["got"][0] == 94 and z["net"][0] == pytest.approx(-.002)


def test_the_average_stock_is_sold_when_the_trade_is():
    n = 60; o, c = np.full((n, 5), 100.0), np.full((n, 5), 100.0); c[40] = 110; o[41:] = 110; c[41:] = 110
    f = pd.DataFrame; w = {"open": o, "high": np.maximum(o, c), "low": np.minimum(o, c), "close": c, "atr": np.ones((n, 5))}
    s = np.zeros((n, 5), bool); s[25] = True; turn = np.full(n, -1); turn[25] = 40                  # everything is sold at the open of day 40, before that day's rise
    z = E.simulate(w, s, 1, out=E.Exit(days=30, rotate=turn), cost=0)
    assert (z["gross"] == 0).all() and np.allclose(E.against_average(z, w, np.ones((n, 5), bool), 1), 0)


def ledger(z, w, side, slots):
    """The account written a second time from its own list of payments: nothing is taken from E.portfolio but the rule in words."""
    C = pd.DataFrame(w["close"]).ffill().to_numpy(); z = z.assign(leave=z["leave"].where(z["how"] != "open", 10 ** 9)); cash, book, out = 1.0, {}, []
    for d in range(len(C)):
        for j in [j for j, p in book.items() if p.leave == d and p.opened and p.enter < d]:
            p = book.pop(j); cash += side * p.shares * p.got - p.cost / 2 * p.shares * p.paid
        value = cash + side * sum(p.shares * w["open"][d, j] for j, p in book.items())
        for p in z[z["enter"] == d].itertuples():
            if len(book) == slots or p.j in book: continue
            gross = sum(q.shares * w["open"][d, j] for j, q in book.items()) if side < 0 else 0
            new = sum(q.shares * (q.paid - w["open"][d, j]) for j, q in book.items() if q.enter == d) if side < 0 else 0        # sold short today: counted at the price paid
            size = min(value / slots, cash / (1 + p.cost / 2) if side > 0 else value - gross - new)
            if size > 1e-9:
                p = pd.Series({**p._asdict(), "shares": size / p.paid}); book[p.j] = p; cash -= side * size + p.cost / 2 * size
        for j in [j for j, p in book.items() if p.leave == d]:
            p = book.pop(j); cash += side * p.shares * p.got - p.cost / 2 * p.shares * p.paid
        out.append(cash + side * sum(p.shares * C[d, j] for j, p in book.items()))
    return np.array(out)


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("out", [E.Exit(days=12), E.Exit(days=12, stop=1.5, target=2), E.Exit(days=20, stop=2, trail=2)])
def test_a_second_ledger_gives_the_same_account_to_the_cent(side, out):
    w = market(days=300, stocks=25, seed=5); s = signals(w["close"].shape, 0.06, 4); z = E.simulate(w, s, side, out=out)
    assert np.allclose(E.portfolio(z, w, side, slots=6)["value"], ledger(z, w, side, 6), atol=1e-10)


@pytest.mark.parametrize("entry", E.ENTRIES)
@pytest.mark.parametrize("side", [1, -1])
def test_every_fill_is_a_price_that_was_there(entry, side):
    w = market(days=400, stocks=30, seed=6); s = signals(w["close"].shape, 0.03, 5); z = E.simulate(w, s, side, entry, E.Exit(days=10, stop=1, target=1.5, trail=2)); e, x, j = z["enter"], z["leave"], z["j"]
    for px, d in ((z["paid"], e), (z["got"], x)):
        assert (px <= w["high"][d, j] + 1e-9).all() and (px >= w["low"][d, j] - 1e-9).all()
    assert (x >= e).all() and (e > z["t"]).all()


def test_missing_days_do_not_stretch_the_holding_time_or_invent_a_price():
    w, s = bars([FLAT, [np.nan] * 4, [np.nan] * 4, [104, 106, 103, 105], [108, 109, 107, 108], FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=3), cost=0)
    assert (z["leave"][0], z["got"][0]) == (23, 105)                              # three sessions of the market, not three prices of the stock
    w, s = bars([FLAT, [np.nan] * 4, [88, 90, 87, 89], FLAT, FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=3, stop=2), cost=0)
    assert (z["leave"][0], z["got"][0], z["how"][0]) == (22, 88, "stop")           # halted, then opens below the stop


def test_a_halted_stock_is_sold_at_its_next_open_not_at_the_price_before_the_halt():
    w, s = bars([FLAT, [100, 101, 99, 100], [np.nan] * 4, [np.nan] * 4, [60, 62, 58, 61], FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=2), cost=0)
    assert (z["got"][0], z["how"][0], z["leave"][0], z["opened"][0]) == (60, "late", 24, True)
    w, s = bars([FLAT, FLAT] + [[np.nan] * 4] * 3); z = E.simulate(w, s, 1, out=E.Exit(days=3), cost=0)
    assert z["how"][0] == "open" and not z["full"][0]                             # halted at the end of the data: not known yet


def test_the_users_example_open_at_125_over_a_target_of_120():
    w, s = bars([FLAT, [125, 126, 88, 90], FLAT, FLAT, FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=3, stop_at=np.full(s.shape, 90.0), target=2), cost=0)
    assert (z["got"][0], z["how"][0], round(z["gross"][0], 6)) == (125, "target", .25)


def test_trades_near_the_end_of_the_data_are_kept_and_labelled():
    w, s = bars([FLAT, [100, 101, 90, 92], FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=10, stop=2), cost=0)
    assert (z["how"][0], z["got"][0], z["full"][0]) == ("stop", 96, False) and E.sample(z).empty        # finished and shown, but not in an average
    w, s = bars([FLAT, [100, 104, 99, 103]]); z = E.simulate(w, s, 1, out=E.Exit(days=10, stop=2), cost=0)
    assert z["how"][0] == "open" and z["got"][0] == 103 and E.endings(z)["still open"] == 1
    assert E.portfolio(z, w, 1, slots=1)["value"].iloc[-1] == pytest.approx(1.03)


def test_counting_only_what_has_ended_would_be_a_biased_choice():
    w = market(days=260, stocks=400, seed=11); s = np.zeros(w["close"].shape, bool); s[200:255] = np.random.default_rng(0).random((55, 400)) < .1
    z = E.simulate(w, s, 1, out=E.Exit(days=60, stop=1), cost=0); done = z[z["how"] != "open"]
    assert E.sample(z).empty and done["gross"].mean() < z["gross"].mean() - .01                       # stops end first
