"""The one follower of trades: nothing from the future, no price nobody could have had, every ending by its name."""
import numpy as np
import pytest

from barstore.trade import follow as F, qualify as Q, rules as R, world as W

nan = float("nan")


def one(rows, sd=.02, lost=False, **k):
    a = np.array(rows, float)
    w = {n: a[:, [i]] for i, n in enumerate(("open", "high", "low", "close"))}
    if a.shape[1] > 4:
        w["volume"] = a[:, [4]]
    return W.plain(w, np.full((len(a), 1), sd), [lost], k.get("doubted"))


flat = lambda p=100.0: (p, p, p, p)
none = (nan,) * 4


def go(w, p=R.USUAL, side=1, h=5, t=0):
    x, y = F.trade(w, [t], [0], side, h, p)
    return {k: v[0] for k, v in x.items()}, {k: v[0] for k, v in y.items()}


def market(n=60, T=120, seed=0, holes=.02):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, .02, (T, n)), 0))
    o = np.vstack([c[:1], c[:-1]]) * np.exp(r.normal(0, .008, c.shape))
    w = {"open": o, "close": c, "high": np.maximum(o, c) * np.exp(abs(r.normal(0, .008, c.shape))), "low": np.minimum(o, c) * np.exp(-abs(r.normal(0, .008, c.shape))), "volume": r.uniform(1, 3, c.shape)}
    gone = r.random(c.shape) < holes
    return {k: np.where(gone, nan, v) for k, v in w.items()}, np.full(c.shape, .02)


def slow(w, t, j, side, h, stop=.75, most=.2, goal=1.5, sd=.02):
    """The plan of Phase 6 told again, one trade and one day at a time."""
    O, H, L, C = (w[k][:, j] for k in ("open", "high", "low", "close"))
    last = next(C[k] for k in range(t, -1, -1) if np.isfinite(C[k]))
    e = O[t + 1]
    if not np.isfinite(e) or side * (e / last - 1) > 1.5 * sd:
        return None
    u = sd * h ** .5
    a, b = e * (1 - side * min(stop * u, most)), e * (1 + side * goal * u)
    for i in range(t + 1, t + h + 1):
        if not np.isfinite(O[i]):
            continue
        if side * (O[i] - b) >= 0:
            return side * (O[i] / e - 1), i
        worst, best = (L[i], H[i]) if side > 0 else (H[i], L[i])
        if side * (worst - a) <= 0:
            return side * ((O[i] if side * (O[i] - a) < 0 else a) / e - 1), i
        if side * (best - b) >= 0:
            return side * (b / e - 1), i
    if np.isfinite(C[t + h]):
        return side * (C[t + h] / e - 1), t + h
    i = next(k for k in range(t + h + 1, len(O)) if np.isfinite(O[k]))
    return side * (O[i] / e - 1), i


@pytest.mark.parametrize("side", [1, -1])
def test_the_follower_equals_a_plain_reading_of_the_rules(side):
    w, sd = market()
    m = W.plain(w, sd)
    t, j = np.repeat([25, 40, 55], 60), np.tile(np.arange(60), 3)
    for h in (5, 10, 21, 42):
        x, y = F.trade(m, t, j, side, h, R.USUAL)
        for k in range(len(t)):
            s = slow(w, t[k], j[k], side, h)
            assert (s is None) == (y["how"][k] == F.NEVER)
            if s:
                assert y["ret"][k] == pytest.approx(s[0], abs=1e-5) and y["out"][k] == s[1]


@pytest.mark.parametrize("name", [*{p.entry for p in R.trials().values()}, *R.BREAKS])
def test_nothing_after_an_entry_or_an_exit_changes_it(name):
    w, sd = market(seed=3)
    t, j = np.full(60, 50), np.arange(60)
    for p in (R.Plan(name, "trail", "fade"), R.Plan(name, "level", "half"), R.Plan(name, "wide", "lock")):
        for side in (1, -1):
            x, y = F.trade(W.plain(w, sd), t, j, side, 21, p)
            for k in np.flatnonzero((x["how"] == F.OPENED) & (y["out"] > 0))[:25]:
                for cut, keys in ((x["at"][k], ("at", "px")), (y["out"][k], ("out", "px_out", "ret"))):
                    v = {a: b.copy() for a, b in w.items()}
                    for a in ("open", "high", "low", "close"):
                        v[a][cut + 1:] *= 3.0
                    x2, y2 = F.trade(W.plain(v, sd), t[[k]], j[[k]], side, 21, p)
                    for q in keys:
                        was, now = (x, x2) if q in ("at", "px") else (y, y2)
                        assert now[q][0] == pytest.approx(was[q][k])


@pytest.mark.parametrize("name", [*R.ENTRIES, *R.BREAKS])
def test_an_order_is_given_only_on_what_is_known_at_its_close(name):
    w, sd = market(seed=5)
    t, j = np.full(60, 50), np.arange(60)
    x = F.enter(W.plain(w, sd), t, j, 1, 21, name)
    k = np.flatnonzero((x["decided"] >= 0) & ~x["limit"])
    if name not in ("recover",):
        assert len(k)
    for i in k[:20]:
        d = x["decided"][i]
        short = {a: b[: d + 1] for a, b in w.items()}
        y = F.enter(W.plain(short, sd[: d + 1]), t[[i]], j[[i]], 1, 21, name)
        assert y["decided"][0] == (d if name != "price" else -1) and y["how"][0] == F.WAITING


def test_a_stock_that_never_trades_again_has_a_price_only_with_proof():
    path = [flat(), flat(), flat(90 + 5), *[none] * 40]
    for lost, how in ((False, F.ENDED), (True, F.UNRESOLVED)):
        x, y = go(one(path, lost=lost), R.HELD)
        assert y["how"] == how and np.isfinite(y["ret"]) == (not lost)
    assert y["how"] not in F.OVER
    x, y = go(one(path), R.HELD)
    assert y["out"] == 2 and y["days"] == 2                                    # its last session, not the end of the time


def test_a_halt_is_held_and_sold_at_the_first_open_after_it():
    path = [flat(), flat(), flat(), *[none] * 6]
    x, y = go(one(path), R.HELD)
    assert y["how"] == F.HALTED and y["out"] == -1
    x, y = go(one([*path, flat(60.0), flat()]), R.HELD)
    assert y["how"] == F.TIME and y["late"] and y["out"] == 9 and y["days"] == 9 and y["ret"] == pytest.approx(-.4)
    assert F.cost([1e9], [.02], [.01], -1, [9])[0] > F.cost([1e9], [.02], [.01], -1, [5])[0]      # a short pays for every day it was held


def test_a_stop_during_a_halt_is_filled_where_it_reopens():
    x, y = go(one([flat(), flat(), none, none, flat(50.0), flat(50.0), flat()]))
    assert y["how"] == F.STOP and y["px_out"] == 50 and y["gap"] < -.4


def test_a_doubtful_price_gives_no_result():
    d = np.zeros((11, 1), int)
    d[4:] = 1
    assert go(one([flat()] * 10, doubted=d), R.HELD)[1]["how"] == F.DOUBT


def test_a_limit_needs_the_price_to_go_through_it():
    p = R.Plan("price", "wide", "time")
    touch, through = (100, 100, 99.0, 100), (100, 100, 98.5, 100)
    assert go(one([flat(), touch, *[flat()] * 8]), p, h=5)[0]["how"] == F.EXPIRED
    x, y = go(one([flat(), through, *[flat()] * 8]), p, h=5)
    assert x["how"] == F.OPENED and x["px"] == pytest.approx(99) and x["limit"]
    x, _ = go(one([flat(), flat(97.0), *[flat()] * 8]), p, h=5)
    assert x["px"] == 97 and not x["limit"]


def test_a_waiting_order_is_withdrawn_when_the_thesis_breaks():
    path = [flat(), flat(90.0), flat(120.0), flat(120.0), *[flat(120.0)] * 6]
    assert go(one(path), R.ENTRY_TRIALS["confirm"])[0]["how"] == F.CANCELLED


def test_half_is_sold_once_and_the_rest_goes_on():
    up = 100 * (1 + .75 * .02 * 5 ** .5)
    path = [flat(), flat(), (100, 104, 100, 100), flat(), flat(), flat(100.0), flat()]
    _, y = go(one(path), R.EXIT_TRIALS["half"])
    assert y["half_at"] == 2 and y["half_px"] == pytest.approx(up, rel=1e-5) and y["ret"] == pytest.approx(.5 * (up / 100 - 1), rel=1e-4)


def test_a_trailing_stop_moves_only_from_the_next_day():
    _, y = go(one([flat(), (100, 130, 100, 129), (129, 129, 127, 128), flat(128), flat(128), flat(128), flat()]), R.STOP_TRIALS["trail"])
    assert y["out"] == 5
    _, y = go(one([flat(), (100, 130, 100, 129), (129, 129, 120, 128), flat(128), flat(128), flat(128), flat()]), R.STOP_TRIALS["trail"])
    assert y["how"] == F.STOP and y["out"] == 2 and y["px_out"] == pytest.approx(130 * (1 - .02 * 5 ** .5), rel=1e-5)


def test_a_name_belongs_to_one_set_of_numbers(monkeypatch):
    a = R.USUAL.id
    assert len({p.id for p in R.trials().values()}) == len(R.trials())
    assert R.plan(a) == R.USUAL
    monkeypatch.setattr(R, "TARGET", 2.0)
    assert R.USUAL.id != a


def test_one_thesis_is_one_opportunity():
    t = np.array([0, 1, 2, 7, 8, 14, 15, 3])
    k = np.array([1, 1, 1, 1, 1, 1, 1, 2])
    assert Q.episodes(k, t, np.full(8, 10)).tolist() == [0, 0, 0, 0, 0, 14, 14, 3]
    assert Q.episodes(np.ones(12, int), np.arange(12), np.full(12, 5)).tolist() == [0] * 5 + [5] * 5 + [10] * 2
