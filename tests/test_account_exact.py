"""A book that says 20 names holds 20 names. Found in phase 7: with 63 parts, 20, 50 and 100 names were the same account of 63."""
import dataclasses

import numpy as np
import pytest

from barstore.book import account as B

T, S = 200, 150
L = B.Limits(name=.2, sector=1.0)


def market(swing=None, sector=None, score=None):
    px = np.full((T, S + 1), 1.0)
    wide = lambda v: np.tile(np.asarray(v, "float32"), (T, 1))
    return B.Market(np.array([f"d{i:03d}" for i in range(T)]), np.array([*(f"T{i}" for i in range(S)), "SPY"], object), px, px.copy(), px, np.full(px.shape, 1e9), np.full(px.shape, .02) if swing is None else wide([*swing, .01]), np.full(px.shape, .01), np.full(S + 1, T),
                    wide(np.arange(S, 0, -1) if score is None else score), np.zeros(S, int), np.ones((T, S), "float32"), group=np.zeros(S, int) if sector is None else np.asarray(sector))


def version(n, **k):
    return B.Version("x", parts=63, both=False, names=n, distinct=True, limits=L, **{"exact": True, **k})


@pytest.mark.parametrize("n", [20, 50, 100])
def test_it_holds_the_names_it_says(n):
    d = B.run(market(), version(n), times=0.0)
    assert set(d["longs"].iloc[70:]) == {n}
    assert d["long"].iloc[-1] / d["equity"].iloc[-1] == pytest.approx(1, abs=.02)


def test_the_earlier_way_is_unchanged_and_is_63_names():
    d = [B.run(market(), version(n, exact=False, least=1), times=0.0)["longs"].iloc[-1] for n in (20, 50, 100)]
    assert d == [63, 63, 63]


def test_by_swings_a_calm_stock_gets_more():
    sw = np.where(np.arange(S) % 2, .01, .04)
    log = []
    B.run(market(swing=sw), version(50, swings=True), times=0.0, log=log)
    held = np.zeros(S)
    for _, k, u, _, _ in log:
        held[k] += u
    calm, wild = held[1::2][held[1::2] > 1], held[::2][held[::2] > 1]
    assert len(calm) + len(wild) == 50 and min(len(calm), len(wild)) >= 20
    assert calm.mean() / wild.mean() == pytest.approx(4, rel=.1)


def test_sectors_in_proportion():
    sec = np.r_[np.zeros(90, int), np.ones(45, int), np.full(15, 2)]                       # the best scores are all in sector 0
    log = []
    B.run(market(sector=sec), version(50, spread=True), times=0.0, log=log)
    held = np.zeros(S)
    for s, k, u, p, _ in log:
        held[k] += u
    assert np.bincount(sec[held > 1e-6]).tolist() == [30, 15, 5]


def test_settings_that_would_do_nothing_are_refused():
    with pytest.raises(ValueError):
        B.run(market(), version(50, exact=False, swings=True))
    with pytest.raises(ValueError):
        B.run(market(), dataclasses.replace(version(50), both=True))
