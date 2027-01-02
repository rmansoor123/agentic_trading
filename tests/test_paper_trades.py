"""The paper trades over simulated evenings: written before the open, never changed, corrected in the open, shadows without money; and the account, the readiness and the ranges behind them."""
import numpy as np
import pandas as pd
import pytest

from barstore.alpha import board as B
from barstore.trade import follow as F, paper as P, portfolio as A, qualify as Q, ranges as RG, readiness as G, rules as R
from barstore.trade.world import World, plain

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=60)]
M = R.USUAL


def world(paths, upto=None, sd=.02, **k):
    """paths: {ticker: closes}; the open is the close before, high and low half a percent away."""
    names, c = list(paths), np.array(list(paths.values()), float).T
    c = c[:upto] if upto else c
    o = np.vstack([c[:1], c[:-1]])
    w = plain({"open": o, "close": c, "high": np.fmax(o, c) * 1.005, "low": np.fmin(o, c) * .995}, np.full(c.shape, sd))
    a = {**w.a, **{n: np.asarray(v)[:len(c)] for n, v in k.items()}}
    return World(np.array(DAYS[:len(c)]), names, a)


def rows(W, *what, **k):
    """Tonight's rows. what: (ticker, side, kind, h)."""
    t = W.T - 1
    return pd.DataFrame([{**dict(zip(P.KEY, x)), "open": True, "shown": True, "strategy": R.strategy(x[2], x[1], x[3], M), "main": M.id, "class": "paper", "order": .4, "state": 0, "yes": 2, "no": 0, "sector": "Energy", "industry": "Oil", "dollars": 5e8, "vol_21": .02, "si": .01, "sd": .02,
                          "close": float(W["last"][t, W.pos[x[0]]]), "report_in": np.nan, "market": "bullish", **k} for x in what], columns=[*P.KEY, "open", "shown", *[c for c in P.FACTS if c not in ("ready", "recorded_at")]])


def run(home, W, q, late=False):
    return P.night(home, W, q, str(W.days[-1]), f"{W.days[-1]}T23:00:00+00:00", late, np.ones((W.T, W.N)), "code")


FLAT = [100.0] * 60
A_, S_ = ("AAA", "buy", "leader", 10), ("BBB", "short", "leader", 10)


def what(e, plan=M.id):
    return e.loc[e["plan"] == plan, "what"].tolist()


def test_an_opportunity_is_written_before_its_entry_and_followed_to_its_end(tmp_path):
    fall = [*[100.0] * 7, 97, 92, 85, *[85.0] * 50]
    paths = {"AAA": fall, "BBB": FLAT}
    r = run(tmp_path, world(paths, 6), rows(world(paths, 6), A_, S_))
    assert set(r["events"]["what"]) == {"order"} and r["events"]["id"].nunique() == 2
    assert set(r["events"]["plan"]) == {M.id, *[p.id for p in P.SHADOWS]}
    for n in range(7, 11):
        r = run(tmp_path, world(paths, n), rows(world(paths, n)))
    e = r["events"][r["events"]["id"].str.startswith("AAA")]
    assert what(e) == ["order", "opened", "closed"]
    got = e[e["plan"].eq(M.id)].set_index("what")
    assert got.at["opened", "session"] == DAYS[6] and got.at["opened", "known_on"] == DAYS[6]                    # the evening after the signal, not before
    stop = 100 * (1 - .75 * .02 * 10 ** .5)
    assert got.at["closed", "price"] == pytest.approx(stop, rel=1e-5) and got.at["closed", "session"] == DAYS[8]
    assert got.at["closed", "pnl"] == pytest.approx(got.at["closed", "net"] * 40 * 100, abs=.01)                 # 2% of $200,000 at $100: 40 shares


def test_a_second_run_of_an_evening_changes_nothing(tmp_path):
    W = world({"AAA": FLAT, "BBB": FLAT}, 6)
    run(tmp_path, W, rows(W, A_))
    was = {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    run(tmp_path, W, rows(W, A_, S_))                                       # even if it found something else
    assert {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()} == was


def test_a_late_run_writes_nothing_new_but_follows_what_was_written(tmp_path):
    paths = {"AAA": FLAT, "BBB": FLAT}
    run(tmp_path, world(paths, 6), rows(world(paths, 6), A_))
    r = run(tmp_path, world(paths, 7), rows(world(paths, 7), A_, S_), late=True)
    assert not (tmp_path / f"seen/{DAYS[6]}.parquet").exists() and set(r["seen"]["ticker"]) == {"AAA"}
    assert what(r["events"]) == ["order", "opened"]
    r = run(tmp_path, world(paths, 8), rows(world(paths, 8), A_, S_))
    assert r["seen"].set_index("ticker")["first"].to_dict() == {"AAA": DAYS[5], "BBB": DAYS[7]}                  # first written down when it could still be


def test_an_opportunity_keeps_its_number_and_a_later_one_gets_its_own(tmp_path):
    paths = {"AAA": FLAT, "BBB": FLAT}
    seen = {}
    for n in range(6, 30):
        W = world(paths, n)
        there = n in (6, 7, 12, 13, 17) or n >= 25
        r = run(tmp_path, W, rows(W, A_) if there else rows(W))
        if there:
            seen[n] = r["tonight"]["id"].item()
    assert seen[6] == seen[7] == seen[12] == seen[13] == f"AAA-buy-leader-10-{DAYS[5]}"
    assert seen[17] == f"AAA-buy-leader-10-{DAYS[16]}" and seen[25] == f"AAA-buy-leader-10-{DAYS[24]}"            # its ten sessions are over; away for more than five


def test_a_changed_price_file_adds_a_line_and_changes_none(tmp_path):
    fall = [*[100.0] * 7, 90, *[90.0] * 52]
    for n in range(6, 10):
        W = world({"AAA": fall}, n)
        r = run(tmp_path, W, rows(W, A_) if n == 6 else rows(W))
    before = r["events"].copy()
    rise = [*[100.0] * 7, 99, *[99.0] * 52]
    r = run(tmp_path, world({"AAA": rise}, 10), rows(W))
    pd.testing.assert_frame_equal(r["events"].iloc[:len(before)], before)
    again = r["fresh"]
    assert "closed" in what(before) and P.unbroken(tmp_path)
    assert again.loc[again["plan"].eq(M.id) & again["what"].eq("corrected"), "note"].str.contains("still open").sum() == 1
    # an ending with another result is corrected once
    other = [*[100.0] * 7, 85, *[85.0] * 52]
    r = run(tmp_path, world({"AAA": other}, 11), rows(W))
    c = r["events"][r["events"]["what"].eq("corrected")]
    n = len(c)
    r = run(tmp_path, world({"AAA": other}, 12), rows(W))
    assert len(r["events"][r["events"]["what"].eq("corrected")]) == n


def test_tampering_is_seen(tmp_path):
    for n in (6, 7):
        W = world({"AAA": FLAT}, n)
        run(tmp_path, W, rows(W, A_))
    assert P.unbroken(tmp_path)
    f = tmp_path / f"events/{DAYS[5]}.parquet"
    x = pd.read_parquet(f)
    x.loc[0, "price"] = 1.0
    x.to_parquet(f, index=False)
    assert not P.unbroken(tmp_path)


def test_what_was_rebuilt_from_the_past_gets_no_orders(tmp_path):
    W = world({"AAA": FLAT, "BBB": FLAT}, 8)
    pd.DataFrame([{"id": f"AAA-buy-leader-10-{DAYS[3]}", **dict(zip(P.KEY, A_)), "first": DAYS[3], "seen": DAYS[6]}]).to_parquet(tmp_path / "seed.parquet", index=False)
    r = run(tmp_path, W, rows(W, A_, S_))
    assert set(r["events"]["id"]) == {f"BBB-short-leader-10-{DAYS[7]}"} and set(r["now"]["id"]) == {f"AAA-buy-leader-10-{DAYS[3]}", f"BBB-short-leader-10-{DAYS[7]}"}
    assert r["now"].set_index("ticker")["reconstructed"].to_dict() == {"AAA": True, "BBB": False}


def test_the_forward_count_waits_for_twenty_finished_evenings(tmp_path):
    for n in range(6, 18):
        W = world({"AAA": FLAT, "BBB": FLAT}, n)
        r = run(tmp_path, W, rows(W, A_, S_) if n == 6 else rows(W))
    j = P.judge(r["seen"][~r["seen"]["reconstructed"]], r["events"], list(W.days))
    main = [x for x in j if x["plan"] == M.id]
    assert {x["strategy"] for x in main} == {R.strategy("leader", "buy", 10, M), R.strategy("leader", "short", 10, M)}
    assert all(x["over"] == 1 and x["closed"] == 1 and "net" not in x for x in main)


def test_a_paper_trade_and_the_study_give_the_same_result(tmp_path):
    r_ = np.random.default_rng(5)
    path = (100 * np.exp(np.cumsum(r_.normal(0, .02, 60)))).tolist()
    for n in range(6, 20):
        W = world({"AAA": path}, n)
        r = run(tmp_path, W, rows(W, A_) if n == 6 else rows(W))
    full = world({"AAA": path})
    for p in (M, *P.SHADOWS):
        x, y = F.trade(full, [5], [0], 1, 10, p)
        e = r["events"][r["events"]["plan"] == p.id]
        if x["how"][0] == F.OPENED:
            assert pd.to_numeric(e.loc[e["what"] == "closed", "ret"]).item() == pytest.approx(y["ret"][0], abs=1e-5), p
        else:
            assert "opened" not in set(e["what"])


# the account
def trades(n=10, **k):
    return pd.DataFrame({"j": range(n), "side": 1, "at": 2, "px": 100.0, "out": 8, "px_out": 100.0, "at_open": False, "half_at": -1, "half_px": np.nan, "away": .05, "sd": .02, "vol_21": .02, "dollars": 1e9, "sector": range(n), "order": np.linspace(1, 0, n), "fee": 0.0, "rate": 0.0} | k)


def many(n, v=100.0):
    return world({f"T{i}": [v] * 20 for i in range(n)})


def test_limits_hold_at_the_fill_and_the_strongest_come_first():
    log = []
    d = A.run(many(80), trades(80), "equal", log=log, first=0)
    assert d["long"].max() <= 1 and d["held"].max() == 50 and {x[1] for x in log} == set(range(50))
    d = A.run(many(80), trades(80, sector=0), "equal", first=0)
    assert d["sector"].max() == pytest.approx(.25, abs=.021)
    d = A.run(many(80), trades(80, side=-1), "risk", first=0)
    assert d["largest"].max() <= .02 + 1e-9 and d["short"].min() >= -1 - 1e-9


def test_one_trade_a_stock_and_a_small_part_of_its_trading():
    d = A.run(many(3), trades(6, j=[0, 0, 0, 1, 1, 2]), "equal", first=0)
    assert d["held"].max() == 3 and d["skipped"].sum() == 3
    d = A.run(many(1), trades(1, dollars=3e5), "equal", first=0)
    assert d["long"].max() == pytest.approx(3000 / 200_000)


def test_both_sides_stay_within_the_net_limit():
    x = trades(40, side=[1] * 30 + [-1] * 10)
    d = A.run(many(40), x, "equal", first=0)
    assert d["net"].abs().max() <= .30 + 1e-9


def test_a_trade_without_a_result_ties_its_money():
    d = A.run(many(2), trades(2, out=[8, -1]), "equal", first=0)
    assert d["held"].iloc[-1] == 1 and d["long"].iloc[-1] == pytest.approx(.02, abs=1e-6)


def test_sizes():
    L = A.Limits()
    x = trades(3, away=[.05, .25, np.nan], vol_21=[.01, .04, .08])
    assert A.wish("equal", x, L).tolist() == [.02] * 3
    assert A.wish("risk", x, L) == pytest.approx([.04, .02, .005 / .35]) and A.wish("swing", x, L) == pytest.approx([.04, .01, .005])


def test_size_by_portfolio_risk_keeps_the_expected_swing_low():
    r_ = np.random.default_rng(2)
    common = np.cumsum(r_.normal(0, .04, 90))
    W = world_long({f"T{i}": (100 * np.exp(common + np.cumsum(r_.normal(0, .005, 90)))).tolist() for i in range(40)})
    x = trades(40, at=70, out=88, px=np.asarray(W["open"][70], float), px_out=np.asarray(W["last"][88], float), vol_21=.04)
    a, b = (A.run(W, x, s, first=60)["long"].max() for s in ("risk", "fitted"))
    assert a > .9 and b < .35                                              # one factor at 63% a year: an eighth to a quarter of the money


def world_long(paths):
    names, c = list(paths), np.array(list(paths.values()), float).T
    o = np.vstack([c[:1], c[:-1]])
    w = plain({"open": o, "close": c, "high": np.fmax(o, c), "low": np.fmin(o, c)}, np.full(c.shape, .02))
    return World(np.array([d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=len(c))]), names, w.a)


# readiness
def state(W, t0=5, side=1, h=10, report=np.nan):
    r = G.look(W, [t0], [W.T - 1], [0], side, h, np.array([report]))
    return G.STATES[int(r["state"][0])], G.CHANGES[int(r["change"][0])]


def test_readiness():
    flat = {"AAA": FLAT}
    form = np.full((60, 1), B.STATES.index("formation"), "int8")
    tired = np.full((60, 1), B.STATES.index("exhaustion"), "int8")
    assert state(world(flat, 6)) == ("ready", "new") and state(world(flat, 6), report=2) == ("reports first", "new")
    assert state(world(flat, 6, micro_up=form)) == ("approaching", "new")
    assert state(world({"AAA": [110.0, *FLAT[1:]]}, 6, micro_up=form, hi20=np.full((60, 1), 110.0))) == ("forming", "new")
    assert state(world({"AAA": [*FLAT[:7], 93.0, 93.0]})) == ("invalidated", "invalidated")
    assert state(world(flat, 9, lean=np.full((60, 1), -1))) == ("invalidated", "invalidated")
    assert state(world(flat, 16)) == ("expired", "unchanged") and state(world(flat, 9, micro_up=tired)) == ("deteriorating", "exhausted")
    assert state(world({"AAA": [*FLAT[:7], 107.0]})) == ("too extended", "unchanged")
    up, dn = (np.full((60, 1), 0.0) for _ in range(2))
    up[6:], dn[6:] = .11, -.11
    assert state(world(flat, 9, avg=up)) == ("ready", "strengthening") and state(world(flat, 9, avg=dn)) == ("ready", "weakening")
    assert state(world(flat, 9, avg=dn), side=-1)[1] == "strengthening"


def test_readiness_knows_nothing_of_the_future():
    r_ = np.random.default_rng(1)
    path = (100 * np.exp(np.cumsum(r_.normal(0, .03, 60)))).tolist()
    for n in range(7, 40):
        a, b = (G.look(w, [5], [n - 1], [0], 1, 42) for w in (world({"AAA": path}, n), world({"AAA": path})))
        assert all(a[k][0] == pytest.approx(b[k][0], nan_ok=True) for k in a)


def test_a_share_is_only_called_a_forecast_where_it_was_one():
    cell = {"n": 500, "for": [.1, .5, 1, 2, 3], "against": [-3, -2, -1, -.5, -.1], "end": [-2, -1, 0, 1, 2], "chance": {"0.5|wide": .6, "2.0|wide": .1}, "days": {"0.5|wide": 4, "2.0|wide": None}}
    s = {"ranges": {"short|10": {"cells": {"turn|all": cell}, "forecast": {"0.5|wide": {"usable": True}, "2.0|wide": {"usable": False}}}}}
    r = RG.tonight(s, "turn", "short", 10, 2, .02, 100.0)
    assert [g["forecast"] for g in r["goals"]] == [True, False] and r["price"]["for"][2] == pytest.approx(100 * (1 - .02 * 10 ** .5), abs=.01) and r["of"] == "all of its kind"
    assert RG.tonight(s, "turn", "buy", 10, 2, .02, 100.0) is None and RG.tonight(s, "leader", "short", 10, 2, .02, 100.0) is None


def test_a_plan_with_other_numbers_is_another_strategy(monkeypatch):
    was = M.id
    monkeypatch.setattr(R, "TARGET", 2.0)
    assert R.USUAL.id != was and not B.classify(True, True, False, R.strategy("leader", "buy", 42, R.USUAL), {"strategy": R.strategy("leader", "buy", 42, R.USUAL).replace(R.USUAL.id, was), "early": {"n": 500, "net": .01}, "late": {"n": 500, "net": .01}}) == B.PAPER


def test_same_thesis():
    assert Q.same_thesis(0, 3, 8, 10) and not Q.same_thesis(0, 3, 9, 10) and not Q.same_thesis(0, 9, 10, 10)
