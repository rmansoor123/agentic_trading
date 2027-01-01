"""Phase 3: wave stages, setups and scores, who is shown, the forward journal and the lab."""
import json
import types

import numpy as np
import pandas as pd
import pytest

from barstore.intel import forward, lab, lifecycle as W, market as K, setups as S, study as Y, tonight as N
from barstore.lab import engine as E

DAYS = 420


def made(tail, volume=None, seed=0):
    """One stock with ordinary daily moves of 1% and then the given daily moves, next to a market of its own."""
    r = np.random.default_rng(seed)
    k = DAYS - len(tail)
    idx = pd.bdate_range("2024-01-01", periods=DAYS).strftime("%Y-%m-%d")
    moves = np.r_[r.choice([-.01, .01], k) * r.uniform(.6, 1.4, k), tail]
    c = pd.DataFrame({"A": 100 * np.cumprod(1 + moves)}, idx)
    v = pd.DataFrame({"A": np.r_[np.full(k, 1e6), volume if volume is not None else np.full(len(tail), 1e6)]}, idx)
    return c, v, pd.Series(100 * np.cumprod(1 + r.normal(0, .005, DAYS)), idx)


def stage(name, tail, volume=None, side=1, seed=0):
    c, v, spy = made(tail, volume, seed)
    return W.category(name, c, v, W.base(c, spy))[side]


def test_a_breakout_on_volume_ignites_and_falling_back_through_the_level_fails():
    quiet = [.001, -.001] * 10
    up = stage("short", [*quiet, .06], np.r_[np.full(20, 1e6), 3e6])
    assert up["stage"][-1, 0] == W.IGNITION
    assert stage("short", [*quiet, .06])["stage"][-1, 0] != W.IGNITION                      # the same rise without volume is not one
    c, v, spy = made([*quiet, .06, -.03, -.06], np.r_[np.full(20, 1e6), 3e6, 1e6, 1e6])
    back = W.category("short", c, v, W.base(c, spy))[1]
    assert back["stage"][-3, 0] == W.IGNITION and back["stage"][-1, 0] == W.FAILED
    assert back["level"][-1, 0] == pytest.approx(c["A"].iloc[-23:-3].max())                         # the level that was broken, not a new one


def test_the_mirror_image_gives_the_mirrored_stage():
    quiet = [.001, -.001] * 10
    assert stage("short", [*quiet, -.06], np.r_[np.full(20, 1e6), 3e6], side=-1)["stage"][-1, 0] == W.IGNITION


def test_a_steady_strong_rise_expands_and_its_break_decays():
    rise = [.02] * 14
    assert stage("short", rise)["stage"][-1, 0] in (W.IGNITION, W.EXPANSION, W.MATURITY)
    gone = stage("short", [*rise, -.05, -.06, -.05])
    assert gone["stage"][-1, 0] in (W.DECAY, W.FAILED)


def test_stages_never_read_the_future():
    c, v, spy = made([.02] * 10 + [-.03] * 5)
    whole = W.category("short", c, v, W.base(c, spy))
    cut = DAYS - 7
    part = W.category("short", c.iloc[:cut], v.iloc[:cut], W.base(c.iloc[:cut], spy.iloc[:cut]))
    for s in (1, -1):
        for k in ("stage", "points", "level", "room", "size"):
            np.testing.assert_allclose(whole[s][k][:cut], part[s][k], equal_nan=True)


def test_a_setup_starts_once():
    a = np.array([[0], [1], [1], [0], [1]])
    assert S.starts(a, 1)[:, 0].tolist() == [False, True, False, False, True]


def test_the_wrong_price_lies_on_the_losing_side():
    for kind in S.TYPES:
        for wave in (1, -1):
            stop = S.stops(kind, wave, 100.0, 101.0 if wave > 0 else 99.0, .02, 5)
            assert (stop < 101) if S.side_of(kind, wave) > 0 else (stop > 99)


def test_an_order_waits_at_the_given_level():
    f = lambda x: np.array(x, float)[:, None]
    w = {"open": f([10, 10, 10, 10]), "high": f([10.9, 10.4, 11.2, 11]), "low": f([9.9, 9.9, 9.9, 10]), "close": f([10, 10, 11, 11]), "atr": f([1, 1, 1, 1])}
    sig = np.zeros((4, 1), bool)
    sig[0] = True
    z = E.simulate(w, sig, 1, "break", out=E.Exit(days=1), wait=2, level=np.full((4, 1), 11.1))
    assert z["paid"].iloc[0] == 11.1 and z["enter"].iloc[0] == 2
    assert E.simulate(w, sig, 1, "break", out=E.Exit(days=1), wait=2, level=np.full((4, 1), 12.0)).empty


def test_five_scores_stay_apart_and_risk_counts_against_the_rank():
    p = pd.DataFrame({"potential_21": [80.], "lean_21": [30.], "tide": [40.], "risk_buy": [20.], "risk_short": [90.]})
    b, s = S.scores(p, 1, 21, np.array([100.])), S.scores(p, -1, 21, np.array([100.]))
    assert b[["potential", "direction", "readiness", "alignment", "risk"]].iloc[0].tolist() == [80, 30, 100, 40, 20]
    assert s[["direction", "alignment", "risk"]].iloc[0].tolist() == [70, 60, 90]
    assert b["rank"].iloc[0] == pytest.approx((80 + 30 + 100 + 40 + 80) / 5)
    assert S.rank(b, "risk").iloc[0] == pytest.approx((80 + 30 + 100 + 40) / 4)


def test_market_states():
    x = pd.DataFrame({"m_spy_200": [.05, -.05, .01, .05], "m_spy_63": [.04, -.06, .01, -.02], "m_above200": [.6, .3, .5, .6], "m_vol": [.008, .02, .006, .008]})
    assert K.regime(x).tolist() == ["bullish", "bearish", "sideways", "transitional"]


def test_group_states():
    n, idx = 6, pd.bdate_range("2025-01-01", periods=120).strftime("%Y-%m-%d")
    flat = np.r_[np.zeros(95), np.full(25, .01)]                                              # weak for long, strong lately
    c = pd.DataFrame({f"{g}{i}": 100 * np.cumprod(1 + (flat - (.004 if g == "a" else 0) * (np.arange(120) < 95) if g == "a" else np.zeros(120)) + 1e-5 * i) for g in "ab" for i in range(n)}, idx)
    g = K.groups(c, pd.DataFrame(True, c.index, c.columns), np.array([x[0] for x in c.columns]))
    assert g["ahead_21"]["a"].iloc[-1] > 0 and g["above"]["a"].iloc[-1] == 1 and g["state"]["a"].iloc[-1] in ("strengthening", "emerging")
    few = K.groups(c.iloc[:, :3], pd.DataFrame(True, c.index, c.columns[:3]), np.array(["a"] * 3))
    assert few["state"]["a"].iloc[-1] is None


def candidates(**more):
    base = {"ticker": list("ABCDEFGH"), "category": "long", "kind": "trend", "side": "buy", "grade": "open", "rank": [90., 80, 70, 60, 55, 54, 40, 95], **{k: 50.0 for k in S.SCORES}}
    return pd.DataFrame({**base, **more})


def test_who_is_shown_and_why_not():
    z = N.choose(candidates(), {"A": 1}, {"B"}).set_index("ticker")
    assert not z.loc["A", "shown"] and "earnings" in z.loc["A", "why"]
    assert "doubtful" in z.loc["B", "why"] and "below the middle" in z.loc["G", "why"]
    assert z.loc[["H", "C", "D", "E", "F"], "shown"].all() and z.loc["H", "place"] == 1
    assert (z["why"].eq("") == z["shown"]).all()


def test_the_system_may_show_nothing():
    z = N.choose(candidates(grade="against"), {}, set())
    assert not z["shown"].any() and z["why"].str.contains("both periods").all()


def test_grades_need_both_periods():
    f = lambda a, b: {"learn": {"ex": a}, "check": {"ex": b}}
    e = lambda m, w=.01: {"mean": m, "low": m - w, "high": m + w, "p": .01}
    assert Y.grade(f(e(.02), e(.02))) == "supported"
    assert Y.grade(f(e(.02), e(.005))) == "open" and Y.grade(f(e(-.02), e(.02))) == "open"
    assert Y.grade(f(e(-.001), e(-.001))) == "against" and Y.grade(None) == "few"


def entry(day="2026-12-30", **more):
    return candidates(as_of=day, sid="x", industry="i", market="bullish", place=1, of=8, shown=True, why="", close=10.0, level_x=1.0, stop_x=.9, agree=0, differ=0, **more)


def test_the_journal_only_grows():
    one = forward.write(None, entry(), "2026-12-31T02:00:00+00:00")
    again = forward.write(one, entry(rank=1.0), "2026-12-31T03:00:00+00:00")
    pd.testing.assert_frame_equal(one, again)
    two = forward.write(one, entry("2026-12-31"), "2027-01-01T02:00:00+00:00")
    assert len(two) == 16 and two.iloc[:8].equals(one)
    with pytest.raises(ValueError, match="after the open"):
        forward.write(None, entry(), "2026-12-31T14:31:00+00:00")


def test_journal_results_use_the_plan_and_ignore_unfinished_trades():
    idx, n = pd.bdate_range("2026-01-05", periods=30).strftime("%Y-%m-%d"), 30
    px = pd.DataFrame({"A": np.r_[np.full(5, 100.), np.linspace(101, 125, 25)], "B": np.full(n, 50.0)}, idx)
    D = types.SimpleNamespace(c=px, o=px, h=px, l=px, raw=px, dv=px * 0 + 1e9, I=np.array(idx), pos={"A": 0, "B": 1}, T=n)
    b = pd.DataFrame({"as_of": [idx[4], idx[27]], "ticker": ["A", "B"], "category": "micro", "kind": "trend", "side": "buy", "stop_x": .9, "level_x": 1.0, "shown": True, "rank": 60.0, **{k: 50.0 for k in S.SCORES}})
    orig = forward.F.eligible
    forward.F.eligible = lambda D: pd.DataFrame(True, D.c.index, D.c.columns)
    try:
        r = forward.results(b, D).set_index("ticker")
    finally:
        forward.F.eligible = orig
    assert r.loc["A", "how"] == "time" and r.loc["A", "full"] and r.loc["A", "net"] == pytest.approx(px["A"].iloc[10] / px["A"].iloc[5] - 1 - 2 * E.costs(np.array([1e9]))[0])
    assert not r.loc["B", "full"]
    j = forward.judge(r.reset_index())
    assert j["over"] == 1 and j["running"] == 1 and "order" not in j


def trades(n=4000, seed=1):
    r = np.random.default_rng(seed)
    d = pd.bdate_range("2014-01-02", "2026-06-30").strftime("%Y-%m-%d").to_numpy()
    z = pd.DataFrame({"kind": r.choice(["trend", "resume"], n), "side": r.choice([1, -1], n).astype("int8"), "exit": "stop", "ticker": "A", "d": r.choice(d, n), "net": r.normal(0, .1, n), "ex": r.normal(0, .1, n), **{k: r.uniform(0, 100, n) for k in S.SCORES},
                      "market": r.choice(list(K.STATES), n), "agree": r.integers(0, 3, n), "differ": r.integers(0, 2, n)})
    return z[lab.COLUMNS]


def test_the_lab_keeps_the_later_years_closed_and_counts_mixes(tmp_path):
    trades().to_parquet(tmp_path / "medium.parquet")
    a = lab.run(tmp_path, {"kinds": ["trend"]})
    assert "check" not in a and a["runs"] == 1 and max(y["y"] for y in a["learn"]["years"]) == "2020"
    lab.run(tmp_path, {"kinds": ["trend"]})
    b = lab.run(tmp_path, {"kinds": ["trend"]}, check=True)
    assert b["runs"] == 1 and min(y["y"] for y in b["check"]["years"]) == "2021"
    c = lab.run(tmp_path, {"kinds": ["resume"], "side": "buy", "agree": 1, "clean": True})
    assert c["runs"] == 2 and c["learn"]["luck"] == pytest.approx(min(1, 2 * c["learn"]["ex"]["p"]), abs=1e-3)
    log = lab.runs(tmp_path / "runs.jsonl")
    assert [x["checked"] for x in log] == [False, True, False]


def test_lab_filters_and_weights(tmp_path):
    trades().to_parquet(tmp_path / "medium.parquet")
    z = lab.pick(tmp_path, lab.clean({"kinds": ["trend"], "side": "short", "markets": ["bearish"], "agree": 1, "clean": True, "most_risk": 60, "weights": {"direction": 2, "risk": 1}, "least": 50}))
    assert (z["side"] == -1).all() and set(z["market"]) == {"bearish"} and (z["agree"] >= 1).all() and (z["differ"] == 0).all() and z["risk"].max() <= 60
    assert z["score"].min() >= 50 and np.allclose(z["score"], (2 * z["direction"] + 100 - z["risk"]) / 3)
    for bad in ({"kinds": []}, {"kinds": ["x"]}, {"category": "../x"}, {"weights": {}}, {"markets": ["y"]}):
        with pytest.raises(ValueError):
            lab.clean(bad)


def test_overlap_finds_repeats_and_conflicts():
    t = pd.DataFrame([{"n": n, "side": s, "ticker": x, "d": "2024-03-05"} for n, s, xs in ((1, "buy", "ABCD"), (2, "buy", "ABCX"), (3, "short", "AYZW")) for x in xs])
    o = Y.overlap(t)
    assert o["redundant"][0]["share"] == .75 and o["conflicts"][0]["both"] == 1


def test_the_shipped_results_are_whole():
    r, w = N.shipped("results.json"), N.shipped("weights.json")
    assert len(r["setups"]) == len(S.TYPES) * 2 * 4 and {m["state"] for m in r["market"]} == set(K.STATES)
    for h in S.HOLD.values():
        assert len(w["horizons"][str(h)]["potential"]) == len(w["used"])
    for c in S.HOLD:
        for u in ("up", "dn"):
            assert len(w["ignition"][c][u]["weights"]) == len(w["ignition"][c][u]["used"]) and len(w["ignition"][c][u]["tenths"]) == 10
    json.dumps(r, allow_nan=False)


def world(px, lost=(), doubt=(), opens=None):
    """Prices as the journal reads them. doubt: (session, stock) days that cannot be trusted."""
    o = px if opens is None else opens
    T, N = px.shape
    bad = np.zeros((T + 1, N), int)
    for t, j in doubt:
        bad[t + 1, j] = 1
    return types.SimpleNamespace(c=px.ffill(limit=3), o=o, h=px, l=px, raw=px, v=px * 0 + 1e6, dv=px * 0 + 1e9, I=np.array(px.index), cols=list(px), pos={c: i for i, c in enumerate(px)}, T=T, lost=np.array([c in lost for c in px]), doubted=bad.cumsum(0))


def lead(ticker, as_of, kind="trend", **more):
    return {"as_of": as_of, "ticker": ticker, "category": "micro", "kind": kind, "side": "buy", "stop_x": .9, "level_x": 1.05 if kind == "before" else 1.0, "shown": True, "why": "", "rank": 60.0, **{k: 50.0 for k in S.SCORES}, **more}


@pytest.fixture
def everyone(monkeypatch):
    monkeypatch.setattr(forward.F, "eligible", lambda D: pd.DataFrame(True, D.c.index, D.c.columns))


def test_every_row_of_the_journal_has_one_clear_status(everyone):
    n = 40
    idx = pd.bdate_range("2026-01-05", periods=n).strftime("%Y-%m-%d")
    px = pd.DataFrame({k: np.full(n, 100.) for k in "ABCDEFGH"}, idx)
    px.loc[idx[14]:, "C"] = np.nan                                                        # C's prices stop without proof, D's with it
    px.loc[idx[14]:, "D"] = np.nan
    px.loc[idx[11], "G"] = np.nan
    D = world(px, lost=("C",), doubt=[(13, 4)])
    b = pd.DataFrame([lead("A", idx[10]), lead("A", idx[12]), lead("B", idx[10], "before"), lead("B", idx[38], "before"), lead("B", idx[36]), lead("C", idx[10]), lead("D", idx[10]), lead("E", idx[10]), lead("F", idx[39]),
                      lead("G", idx[10]), lead("X", idx[10]), lead("H", idx[10], close=50.0)])
    r = forward.results(b, D)
    assert r["status"].tolist() == ["completed", "repeat", "unfilled", "pending", "running", "unresolved", "completed", "unresolved", "pending", "unfilled", "unresolved", "unresolved"]
    assert r.loc[6, "how"] == "stopped trading" and r.loc[r["status"].ne("completed") & r["status"].ne("running"), "net"].isna().all()
    assert "symbol" in r.loc[10, "reason"] and "changed" in r.loc[11, "reason"] and "doubtful" in r.loc[7, "reason"]
    j = forward.judge(r)
    assert j["over"] == 2 and sum(x["shown"] + x["left"] for x in j["status"]) == len(b)


def test_the_frozen_plan_decides_even_when_the_rules_change_later(everyone, monkeypatch):
    idx = pd.bdate_range("2026-01-05", periods=30).strftime("%Y-%m-%d")
    D = world(pd.DataFrame({"A": np.linspace(100, 130, 30)}, idx))
    b = pd.DataFrame([lead("A", idx[4])])
    plan = b[forward.KEY].assign(trigger="open", valid=1, use_stop=True, hold=5, cost=.01, borrow=.01, persona="momentum", swing=.01, points=2, facts="{}")
    one = forward.results(b, D, plan)
    monkeypatch.setitem(S.HOLD, "micro", 9)
    monkeypatch.setattr(E, "LIQUID", ((0.0, .5, .5),))
    two = forward.results(b, D, plan)
    assert one["frozen"].all() and one["net"].iloc[0] == pytest.approx(two["net"].iloc[0]) and one["left"].iloc[0] == idx[10]
    assert one["net"].iloc[0] == pytest.approx(D.c["A"].iloc[10] / D.c["A"].iloc[5] - 1 - .02)


def test_a_result_is_settled_once():
    r = pd.DataFrame([lead("A", "2026-12-30", status="completed", reason="", entered="a", left="b", how="time", net=.02, ex=.01, worst=-.01, full=True)])
    book, same, n = forward.settle(None, r, "2027-01-08")
    assert n == 0 and len(book) == 1
    book2, kept, n = forward.settle(book, r.assign(net=.5), "2027-02-08")
    assert n == 1 and kept["net"].iloc[0] == .02 and book2.equals(book)
    _, kept, n = forward.settle(book, r.assign(net=np.nan, status="unresolved"), "2027-02-08")
    assert n == 1 and kept["status"].iloc[0] == "completed"


def test_an_evening_without_setups_is_written_down_and_lines_are_chained(tmp_path):
    f = tmp_path / "evenings.jsonl"
    assert forward.note(f, {"as_of": "2026-12-30", "looked": 0, "shown": 0}, "2026-12-31T02:00:00+00:00")
    assert not forward.note(f, {"as_of": "2026-12-30", "looked": 5, "shown": 1}, "2026-12-31T03:00:00+00:00")
    assert not forward.note(f, {"as_of": "2026-12-31", "looked": 5, "shown": 1}, "2027-01-04T15:00:00+00:00")       # after the open
    assert forward.note(f, {"as_of": "2026-12-31", "looked": 5, "shown": 1}, "2027-01-01T03:00:00+00:00") and forward.whole(f)
    f.write_text(f.read_text().replace('"looked": 0', '"looked": 9'))
    assert not forward.whole(f)


def test_no_candidates_and_missing_scores():
    none = N.choose(pd.DataFrame(columns=N.EMPTY), {}, set())
    assert none.empty and {"shown", "why", "place", "of"} <= set(none)
    z = candidates()
    z.loc[0, "risk"] = np.nan
    z["rank"] = S.rank(z)
    z = N.choose(z, {}, set())
    assert np.isnan(z.loc[0, "rank"]) and z.loc[0, "why"] == "Its risk score is missing" and z["shown"].sum() == 5


def test_an_ending_counts_only_when_the_test_data_proves_it_and_doubts_are_counted():
    from types import SimpleNamespace
    from barstore.intel import forward
    days = [f"2027-01-{d:02d}" for d in range(4, 9)]
    o = pd.DataFrame(1.0, days, ["GONE", "LIVE", "SWAP"])
    o.loc[days[2]:, ["GONE", "SWAP"]] = np.nan
    D = SimpleNamespace(o=o, I=np.array(days), T=5, N=3, cols=list(o), pos={"GONE": 0, "LIVE": 1, "SWAP": 2})
    z = pd.DataFrame({"ticker": ["LIVE", "LIVE", "OTHER"], "date": [days[1], days[3], days[0]], "kind": "gap", "doubt": [True, False, True]})
    forward.trust(D, z, pd.DataFrame({"ticker": ["GONE~", "SWAP~"], "last": [days[1], "2020-01-02"], "kind": "delisted"}))
    assert D.lost.tolist() == [False, True, True]                       # proven; still trading, so never asked; the same symbol of another time proves nothing
    assert D.doubted[:, 1].tolist() == [0, 0, 1, 1, 1, 1] and D.doubted[:, 0].sum() == 0


def test_scores_are_kept_once_and_only_before_the_open():
    from barstore.book import live
    new = lambda d, at: pd.DataFrame({"date": [d], "ticker": ["A"], "sector": ["S"], "beta": [1.0], "score": [.5], "recorded_at": [at]})
    a = live.add_scores(None, new("2026-12-31", "2027-01-01T01:00:00+00:00"))
    assert len(a) == 1 and len(live.add_scores(a, new("2026-12-31", "2027-01-01T02:00:00+00:00"))) == 1
    assert len(live.add_scores(a, new("2027-01-04", "2027-01-05T20:00:00+00:00"))) == 1
    assert len(live.add_scores(a, new("2027-01-04", "2027-01-05T02:00:00+00:00"))) == 2


def test_orders_are_compared_within_an_evening_and_side():
    import json
    from barstore.intel import forward, setups as S
    r = np.random.default_rng(0)
    n = 400
    x = pd.DataFrame({"as_of": np.repeat([f"2027-01-{d:02d}" for d in range(4, 8)], 100), "ticker": [f"T{i}" for i in range(n)], "category": "short", "kind": "trend", "side": ["buy", "short"] * 200, "net": 0.0, "rank": r.random(n) * 100, **{k: r.random(n) * 100 for k in S.SCORES}})
    good = r.normal(size=n)
    x["ex"] = good + np.repeat([5, 0, -5, 0], 100)                                        # good and bad weeks for everybody
    s = np.where(x["side"] == "buy", 1, -1)
    plans = x[forward.KEY].assign(facts=[json.dumps({"r_126": v}) for v in s * good], answers="")
    o = {z["by"]: z for z in forward.order(x, plans)}
    assert o["six-month return"]["like"] > .99 and o["six-month return"]["gap"] > 1 and abs(o["rank"]["like"]) < .2
    assert "calm swings" not in o and set(f"rank without {k}" for k in S.SCORES) <= set(o)


def test_plain_rules_order_a_setup_by_side():
    from barstore.intel import matrix as M
    q = pd.DataFrame({"ticker": list("ABAB"), "category": "short", "kind": "trend", "side": ["buy", "buy", "short", "short"]})
    f = pd.DataFrame({"r_126": [.5, -.1], "vol_21": [.01, .03], "r_5": [.1, 0], "dollars": [1, 2]}, index=["A", "B"])
    assert M.simple(q, f)["momentum"].tolist() == [1, 2, 2, 1] and M.simple(q, f)["calm"].tolist() == [1, 2, 1, 2] and M.simple(q, f)["reversal"].tolist() == [2, 1, 1, 2]
