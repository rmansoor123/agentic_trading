"""The 14 checks of the test engine from the user's feedback, section 10, in its order."""
import numpy as np
import pandas as pd
import pytest

from barstore.lab import engine as E


def market(days=1500, stocks=60, seed=0, vol=0.02):
    g = np.random.default_rng(seed)
    r = g.normal(0.0003, vol, (days, stocks))
    c = 50 * np.cumprod(1 + r, 0)
    o = np.vstack([c[:1], c[:-1]]) * (1 + g.normal(0, 0.003, c.shape))
    return with_range(o, np.maximum(o, c) * (1 + abs(g.normal(0, 0.004, c.shape))), np.minimum(o, c) * (1 - abs(g.normal(0, 0.004, c.shape))), c)


def with_range(o, h, l, c):
    f = pd.DataFrame
    return {"open": o, "high": h, "low": l, "close": c, "atr": E.average_range(f(h), f(l), f(c)).to_numpy()}


def signals(shape, share, seed):
    s = np.random.default_rng(seed).random(shape) < share
    s[:20] = False
    return s


def lift(w, sig, per_day, days=10):
    """Adds `per_day` to a stock's daily return over the `days` sessions after each signal's entry."""
    add = np.zeros(sig.shape)
    for t, j in zip(*np.nonzero(sig)):
        add[t + 2:t + 2 + days, j] += per_day
    f = np.cumprod(1 + add, 0)
    before = np.vstack([np.ones((1, f.shape[1])), f[:-1]])
    return with_range(w["open"] * before, np.maximum(w["high"] * before, w["close"] * f), np.minimum(w["low"] * before, w["close"] * f), w["close"] * f)


def judge(w, sig, side=1, days=11):
    z = E.simulate(w, sig, side, out=E.Exit(days=days), cost=0)
    ex = z["gross"] - E.against_average(z, w, np.ones(sig.shape, bool), side)
    day = pd.Series(pd.bdate_range("2015-01-01", periods=len(sig)).strftime("%Y-%m-%d").to_numpy()[z["t"]])
    return z, ex, *E.steadiness(ex, day, days)


def test_01_a_planted_edge_is_found():
    w = market(); s = signals(w["close"].shape, 0.004, 1)
    _, ex, t, _ = judge(lift(w, s, 0.003), s)
    assert t > 3 and 0.015 < ex.mean() < 0.045                    # 3% planted


def test_02_a_planted_loss_is_found_and_a_short_gains_from_it():
    w = market(); s = signals(w["close"].shape, 0.004, 1); down = lift(w, s, -0.003)
    assert judge(down, s)[2] < -3 and judge(down, s, side=-1)[2] > 3


def test_03_random_signals_pass_no_more_often_than_chance():
    w = market(days=1000); t = np.array([judge(w, signals(w["close"].shape, 0.01, k))[2] for k in range(100)])
    assert (np.abs(t) >= 3).mean() <= 0.03 and (np.abs(t) >= 2).mean() <= 0.12 and abs(t.mean()) < 0.35 and 0.75 < t.std() < 1.3


def bars(rows):
    """One stock with 20 flat days at 100 (range 2), then `rows` of open, high, low, close."""
    a = np.array([[100, 101, 99, 100]] * 20 + rows, float)
    s = np.zeros((len(a), 1), bool); s[19] = True
    return with_range(*(a[:, [k]] for k in range(4))), s


FLAT = [100, 101, 99, 100]


@pytest.mark.parametrize("side,entry,out,rows,want", [
    (1, "open", E.Exit(days=2), [[102, 103, 101, 102], FLAT, [104, 106, 103, 105]], (102, 105, "time")),
    (1, "close", E.Exit(days=2), [[102, 103, 101, 103], FLAT, [104, 106, 103, 105]], (103, 105, "time")),
    (1, "open", E.Exit(days=3, stop=2), [[100, 101, 99, 100], [98, 99, 95, 97], FLAT, FLAT], (100, 96, "stop")),
    (1, "open", E.Exit(days=3, stop=2), [[100, 101, 99, 100], [90, 92, 88, 91], FLAT, FLAT], (100, 90, "stop")),              # a gap fills at the open, not at the stop
    (1, "open", E.Exit(days=3, stop=2, target=2), [[100, 101, 99, 100], [100, 109, 99, 107], FLAT, FLAT], (100, 108, "target")),
    (1, "open", E.Exit(days=3, stop=2, target=2), [[100, 101, 99, 100], [100, 109, 95, 107], FLAT, FLAT], (100, 96, "stop")),     # both touched: the stop counts
    (-1, "open", E.Exit(days=3, stop=2, target=2), [[100, 101, 99, 100], [98, 99, 91, 93], FLAT, FLAT], (100, 92, "target")),
    (1, "break", E.Exit(days=1), [[100, 100.5, 99, 100], [100, 102, 100, 101.5], [101, 103, 101, 102], FLAT, FLAT], (101, 102, "time")),
    (1, "limit", E.Exit(days=1), [[100, 101, 99.5, 100], [99.5, 100, 98, 99], [99, 101, 99, 100.5], FLAT, FLAT], (99, 100.5, "time")),
    (1, "open", E.Exit(days=4, trail=2), [[100, 101, 99, 100], [105, 111, 104, 110], [109, 110, 105, 106], FLAT, FLAT], (100, 106, "stop")),  # trails to 110 - 4
])
def test_04_hand_worked_trades(side, entry, out, rows, want):
    w, s = bars(rows)
    z = E.simulate(w, s, side, entry, out, cost=0)
    assert len(z) == 1 and (z["paid"][0], round(z["got"][0], 6), z["how"][0]) == want
    assert z["gross"][0] == pytest.approx(side * (want[1] / want[0] - 1))


def test_04a_a_stop_given_as_a_price():
    w, s = bars([[100, 101, 99, 100], [98, 99, 95, 97], FLAT, FLAT, FLAT]); at = np.full(s.shape, 97.0)
    z = E.simulate(w, s, 1, out=E.Exit(days=3, stop_at=at, target=2), cost=0)
    assert (z["got"][0], z["how"][0]) == (97, "stop") and z["risk"][0] == pytest.approx(.03)


def test_04b_orders_that_never_fill_are_not_trades_and_a_broken_idea_leaves_at_the_next_open():
    w, s = bars([[99, 100, 98.9, 99.5]] * 6)
    assert E.simulate(w, s, 1, "break").empty
    w, s = bars([[100, 101, 99, 100], [100, 101, 97, 98], [97, 98, 96, 97], FLAT, FLAT]); leave = np.zeros(s.shape, bool); leave[21] = True
    z = E.simulate(w, s, 1, "open", E.Exit(days=4, leave=leave), cost=0)
    assert (z["got"][0], z["how"][0], z["leave"][0]) == (97, "broken", 22)


def test_05_a_stock_picked_every_month_end_is_held_every_month_in_trades_and_in_the_account():
    w = market(days=300, stocks=3); s = np.zeros((300, 3), bool); ends = np.arange(30, 270, 20); s[ends] = True
    turn = np.full(300, -1); turn[ends] = ends + 21                                # sold at the open where the next list is bought
    z = E.simulate(w, s, 1, out=E.Exit(days=25, rotate=turn), cost=0)
    assert len(z) == 36 and set(z["how"]) == {"renewed"}
    p = E.portfolio(z, w, 1, slots=3)
    assert (p["held"].loc[31:270] == 3).all()                                      # never empty, never skipping a month
    assert len(E.simulate(w, s, 1, out=E.Exit(days=21))) == 18                     # the old fault, kept visible


def test_06_no_stock_is_held_twice_and_the_account_never_exceeds_its_slots():
    w = market(days=400); s = signals(w["close"].shape, 0.05, 2); z = E.simulate(w, s, 1)
    for _, g in z.groupby("j"):
        assert (g["enter"].to_numpy()[1:] > g["leave"].to_numpy()[:-1]).all()
    p = E.portfolio(z, w, 1, slots=10)
    assert p["held"].max() <= 10 and p["invested"].max() < 1.25


def test_07_an_edge_that_exists_only_in_one_market_state_is_found_there():
    w = market(days=2400); s = signals(w["close"].shape, 0.005, 3); state = (np.arange(2400) // 120) % 2 == 0
    good = s & state[:, None]; w = lift(w, good, 0.003)
    assert judge(w, good)[2] > 3 and abs(judge(w, s & ~state[:, None])[2]) < 3


def test_08_better_ranked_trades_do_better_when_the_ranking_is_real():
    w = market(days=2000); s = signals(w["close"].shape, 0.01, 4); q = np.random.default_rng(5).random(s.shape)
    w = lift(w, s & (q > 0.8), 0.004)
    z = E.simulate(w, s, 1, out=E.Exit(days=11), rank=q, cost=0); by = z.groupby(pd.cut(z["rank"], 5))["gross"].mean().to_numpy()
    assert by[4] > by[:4].max() + 0.02
    assert E.account(E.portfolio(z, w, 1, slots=5)["value"])["a_year"] > E.account(E.portfolio(z.assign(rank=-z["rank"]), w, 1, slots=5)["value"])["a_year"]


def test_09_missing_prices_are_never_made_up():
    w, s = bars([[np.nan] * 4, FLAT, FLAT, FLAT])
    assert E.simulate(w, s, 1, out=E.Exit(days=2)).empty                           # no open, no trade
    w, s = bars([FLAT, [100, 101, 99, 90]] + [[np.nan] * 4] * 14)
    z = E.simulate(w, s, 1, out=E.Exit(days=4), cost=0)
    assert (z["got"][0], z["how"][0], z["leave"][0]) == (90, "stopped trading", 21)


def test_10_a_split_makes_no_profit(tmp_path):
    from barstore.lab import fast_bars
    d = [x.strftime("%Y-%m-%d") for x in pd.bdate_range("2026-01-01", periods=40)]; raw = np.where(np.arange(40) < 25, 100.0, 50.0)
    pd.DataFrame({"ticker": "A", "date": d, "open": raw, "high": raw, "low": raw, "close": raw, "volume": 1e6}).to_parquet(tmp_path / "bars.parquet")
    pd.DataFrame({"ticker": ["A"], "date": [d[25]], "ex_date": [d[25]], "type": ["split"], "value": [2.0], "ratio": [2.0], "amount": [2.0]}).to_parquet(tmp_path / "corporate_actions.parquet")
    try:
        w = fast_bars.tables(str(tmp_path), ["A"], d[0], d[-1], d)
    except Exception as e:                                                       # noqa: BLE001
        pytest.fail(f"stored-price format changed: {type(e).__name__}: {e}")
    w = with_range(*(w[k].to_numpy() for k in ("open", "high", "low", "close"))); s = np.zeros((40, 1), bool); s[20] = True
    assert E.simulate(w, s, 1, out=E.Exit(days=10), cost=0)["gross"][0] == pytest.approx(0)


def test_11_costs_are_paid_both_ways():
    w = market(days=300); s = signals(w["close"].shape, 0.01, 6)
    a, b = (E.simulate(w, s, 1, cost=k) for k in (0, 0.002))
    assert np.allclose(a["net"] - b["net"], 0.004)
    assert E.portfolio(b, w, 1)["value"].iloc[-1] < E.portfolio(a, w, 1)["value"].iloc[-1]


@pytest.mark.parametrize("entry", E.ENTRIES)
def test_12_removing_the_future_changes_no_finished_trade(entry):
    w = market(days=400); s = signals(w["close"].shape, 0.02, 7); x = E.Exit(days=10, stop=2, target=2, trail=3)
    full, cut = E.simulate(w, s, 1, entry, x), E.simulate({k: v[:300] for k, v in w.items()}, s[:300], 1, entry, x)
    pd.testing.assert_frame_equal(full[full["t"] < 280].reset_index(drop=True), cut[cut["t"] < 280].reset_index(drop=True))


def test_13_every_stock_against_the_average_is_exactly_zero():
    w = market(days=200); s = np.zeros(w["close"].shape, bool); s[50] = True
    z = E.simulate(w, s, 1, cost=0)
    assert abs((z["gross"] - E.against_average(z, w, np.ones(s.shape, bool), 1)).mean()) < 1e-12


def slow(w, s, side, days, stop, target):
    """The same trades written a second time, one stock and one day at a time."""
    out, (O, H, L, C, A) = [], (w[k] for k in ("open", "high", "low", "close", "atr"))
    for j in range(s.shape[1]):
        t = 0
        while t < len(s):
            if not s[t, j] or t + 1 + days >= len(s):
                t += 1; continue
            e, risk = O[t + 1, j], stop * A[t, j]; line, goal, px = e - side * risk, e + side * target * risk, None; at_open = False
            for d in range(t + 1, t + 2 + days):
                bad, good = (L[d, j], H[d, j]) if side > 0 else (H[d, j], L[d, j])
                if d > t + 1 and not min(line, goal) < O[d, j] < max(line, goal):
                    px, at_open = O[d, j], True; break
                if side * (bad - line) <= 0:
                    px = line; break
                if side * (good - goal) >= 0:
                    px = goal; break
            else:
                px = C[d, j]
            out.append((t, j, d, round(side * (px / e - 1), 10))); t = d - at_open                    # sold at the open: that day's open can buy again
    return sorted(out)


@pytest.mark.parametrize("side", [1, -1])
def test_14_a_second_independent_version_gives_the_same_trades(side):
    w = market(days=500, stocks=25, seed=9); s = signals(w["close"].shape, 0.03, 8); jump = np.where(np.random.default_rng(1).random(w["open"].shape) < .2, 1.06, 1.0)
    w["open"] = w["open"] * jump; w["high"], w["low"] = np.maximum(w["high"], w["open"]), np.minimum(w["low"], w["open"])       # many days open far above and close far below
    z = E.simulate(w, s, side, out=E.Exit(days=12, stop=1.5, target=2), cost=0); z = z[z.t + 1 + 12 < 500]
    assert sorted(zip(z["t"], z["j"], z["leave"], z["gross"].round(10))) == slow(w, s, side, 12, 1.5, 2) and len(z) > 200


def test_the_account_adds_up_for_one_trade():
    w, s = bars([[100, 101, 99, 100], [100, 111, 99, 110], [110, 121, 109, 120], FLAT]); z = E.simulate(w, s, 1, out=E.Exit(days=2), cost=0)
    assert E.portfolio(z, w, 1, slots=1)["value"].iloc[-1] == pytest.approx(1.2)
    z = E.simulate(w, s, -1, out=E.Exit(days=2), cost=0); assert E.portfolio(z, w, -1, slots=1)["value"].iloc[-1] == pytest.approx(0.8)


def test_labels():
    assert E.stage(0.01, 0.01, 3.2, 0.01) == "Under validation" and E.stage(0.01, 0.01, 2.2, 0.01) == "Promising"
    assert E.stage(0.0, 0.0, 0.2, 0.014) == "Inconclusive" and E.stage(0.0, 0.0, 0.2, 0.002) == "Rejected" and E.stage(0, 0, float("nan"), 0) == "Inconclusive"


def test_11b_thin_stocks_cost_more_and_shorts_pay_to_borrow():
    k = E.costs(np.array([[1e9, 1e8, 3e7, np.nan]]))[0]
    assert k[0] < k[1] < k[2] == k[3] and k == pytest.approx([.0007, .0012, .0022, .0022])
    w = market(days=300, stocks=2); s = signals((300, 2), 0.02, 6); each = np.tile([[.001, .002]], (300, 1))
    z = E.sample(E.simulate(w, s, -1, out=E.Exit(days=21), cost=each, borrow=.0252))
    assert np.allclose(z["gross"] - z["net"], np.where(z["j"] == 0, .002, .004) + .0021)
    b = E.simulate(w, s, 1, out=E.Exit(days=21), cost=each, borrow=.0252)
    assert np.allclose(b["cost"], np.where(b["j"] == 0, .002, .004))                # buyers do not borrow
