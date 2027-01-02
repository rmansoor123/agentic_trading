"""Phase 9: the size of the whole book, hedges that take out a part of the beta, accounts that go on from where they stood, and where every dollar came from."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from barstore.book import account as A, explain as EX
from test_book_account import market

L = A.Limits(name=.2, short=.2, sector=1.0, net=2.0, dollars=0)
V = A.Version("x", parts=5, both=False, names=10, distinct=True, exact=True, limits=L)


def easy(M):
    M.short[:] = .01
    return M


def test_without_the_new_settings_nothing_changed():
    M = easy(market(T=90))
    d = A.run(M, V)
    pd.testing.assert_frame_equal(d, A.run(replace(M, dial=np.ones(90)), V))
    pd.testing.assert_frame_equal(d, A.run(M, replace(V, beta=9.0)))


def test_the_dial_is_followed_at_the_next_open_and_only_in_steps():
    M = easy(market(T=60, flat=True))
    size = np.ones(60)
    size[20:], size[30:], size[40:] = .5, .55, 1.0
    d = A.run(replace(M, dial=size), V, times=0)
    part = (d["long"] / d["equity"]).to_numpy()
    assert part[20] == pytest.approx(1, abs=.03) and part[21] == pytest.approx(.5, abs=.03) and part[35] == pytest.approx(.5, abs=.03) and part[41] == pytest.approx(1, abs=.03)


def test_the_beta_of_the_whole_is_held_down():
    M = easy(market(T=60, flat=True))
    M.beta[:] = 1.6
    d = A.run(M, replace(V, beta=1.0), times=0)
    assert ((d["long"] / d["equity"]).iloc[10:] * 1.6).max() <= 1.0 + 1e-6 and (d["long"] / d["equity"]).iloc[-1] > .58


@pytest.mark.parametrize("matched", [False, True])
def test_a_part_hedge_takes_out_its_part_and_the_buys_stay(matched):
    M = easy(market(T=60, flat=True))
    M.beta[:, 20:] = .8                                                          # the buys may be any stock; partners are the last 20
    M.score[:, 20:] = -5
    M.beta[:, :20] = 1.5
    pair = np.full((60, 40, 1), -1, "int32")
    pair[:, :20, 0] = np.arange(20, 40)
    d = A.run(replace(M, pair=pair) if matched else M, replace(V, part=.3), times=0)
    e = d.iloc[10:]
    want = .3 * 1.5 * e["long"]
    out = -e["short"] * .8 - e["hedge"]
    assert np.allclose(out / want, 1, atol=.06)
    assert (e["shorts"] == e["longs"]).all() if matched else (e["short"] == 0).all()
    assert (e["long"] / e["equity"]).min() > .93


def test_a_matched_short_leaves_with_its_buy_is_covered_when_it_runs_and_can_be_recalled():
    M = easy(market(T=60, flat=True))
    M.score[:, 20:] = -5
    pair = np.full((60, 40, 1), -1, "int32")
    pair[:, :20, 0] = np.arange(20, 40)
    N = replace(M, pair=pair)
    z = []
    A.run(N, replace(V, part=.3), times=0, log=z)
    x = pd.DataFrame(z, columns=["s", "j", "q", "p", "fee"])
    first = x[(x["j"] >= 20) & (x["j"] < 40)].sort_values("s").iloc[0]
    j, s = int(first["j"]), int(first["s"])
    assert first["q"] < 0
    up = replace(N, close=N.close.copy(), open=N.open.copy(), raw=N.raw.copy())
    for a, b in ((up.close, s + 1), (up.raw, s + 1), (up.open, s + 2)):
        a[b:, j] *= 1.10                                                        # two units are 2 x 1% x root of 5 = 4.5%
    w = []
    A.run(up, replace(V, part=.3), times=0, log=w)
    y = pd.DataFrame(w, columns=["s", "j", "q", "p", "fee"])
    assert y[(y["j"] == j) & (y["q"] > 0)]["s"].min() == s + 2
    r = []
    A.run(N, replace(V, part=.3, recall=2), times=0, log=r)
    y = pd.DataFrame(r, columns=["s", "j", "q", "p", "fee"])
    assert y[(y["j"] == j) & (y["q"] > 0)]["s"].min() == s + 2                     # called at the third close it was wanted, covered at the open after


def variants(T=140):
    M = easy(market(T=T, seed=3))
    r = np.random.default_rng(5)
    pair = r.integers(-1, 40, (T, 40, 2)).astype("int32")
    pair[pair == np.arange(40)[None, :, None]] = -1
    dial = np.clip(1 + np.cumsum(r.normal(0, .05, T)), .3, 1)
    M.open[50:53, 7], M.settle[11] = np.nan, 80
    return [(M, V), (replace(M, dial=dial), V), (M, replace(V, beta=.8)), (M, replace(V, part=.3)), (replace(M, pair=pair), replace(V, part=.3)), (replace(M, pair=pair), replace(V, part=.3, recall=3))]


@pytest.mark.parametrize("k", range(6))
def test_an_account_that_stops_every_evening_is_the_same_account(k):
    M, v = variants()[k]
    whole = A.run(M, v, state={})
    st, rows = {}, []
    for a, b in ((0, 0), (1, 1), (2, 40), (41, 41), (42, 97), (98, 139)):
        rows.append(A.run(M, v, first=a, last=b, state=st))
    pd.testing.assert_frame_equal(whole, pd.concat(rows))
    pd.testing.assert_frame_equal(whole, A.run(M, v))


@pytest.mark.parametrize("k", range(6))
def test_every_part_of_the_result_adds_up(k):
    M, v = variants()[k]
    z = []
    d = A.run(M, v, log=z)
    x = EX.days(M, d, z)
    assert np.allclose(x[list(EX.PARTS)].sum(axis=1), x["all"], atol=1e-12)
    assert np.allclose(x["all"].iloc[1:], d["equity"].pct_change().iloc[1:], atol=1e-12)
    assert (x["costs"] <= 0).all() and (x["borrowing"] <= 0).all() and x["market"].abs().sum() > 0
    s = EX.summary(x)
    assert s["left_over"] == 0 and sum(s["parts"].values()) == pytest.approx(s["all"], abs=5e-4)


def test_the_parts_are_called_by_their_right_names():
    """Every stock moves exactly with the market: nothing is stock or sector. Then one sector moves alone: nothing else is."""
    M = easy(market(T=40, flat=True))
    step = np.ones(40)
    step[10:] = np.cumprod(np.full(30, 1.01))
    all_ = replace(M, close=M.close * step[:, None], raw=M.raw * step[:, None], open=M.open * np.r_[1, step[:-1]][:, None])
    z = []
    x = EX.days(all_, A.run(all_, V, log=z, times=0), z).sum()
    assert x["market"] > .2 and all(abs(x[k]) < 1e-9 for k in ("sector", "choice", "size"))
    one = replace(M, close=M.close.copy(), raw=M.raw.copy(), open=M.open.copy())
    own = np.flatnonzero(M.sector == 2)
    one.close[:, own] *= step[:, None]; one.raw[:, own] *= step[:, None]; one.open[:, own] *= np.r_[1, step[:-1]][:, None]
    z = []
    x = EX.days(one, A.run(one, V, log=z, times=0), z).sum()
    assert x["sector"] > .02 and abs(x["market"]) < 1e-9 and abs(x["choice"]) < 1e-9 and abs(x["size"]) < 1e-9
