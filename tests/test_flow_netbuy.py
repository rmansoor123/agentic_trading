import math

import numpy as np
import pytest

from barstore.flow import netbuy as N


def test_tick_rule_signs_and_zero_ticks_keep_the_last_sign():
    r = N.TickRule()
    assert [r.sign(p) for p in (10, 10.1, 10.1, 10.0, 10.0, 10.2)] == [0, 1, 1, -1, -1, 1]


def test_net_buying_accumulates_and_thins_points():
    nb = N.NetBuying()
    for m, (p, v) in enumerate([(10, 100), (10.1, 200), (10.0, 50), (10.0, 25)]):
        nb.update(p, v, m)
    assert nb.buy == 200 and nb.sell == 75 and nb.net == 125
    assert nb.ratio == pytest.approx(125 / 275)
    assert nb.points() == [[0, 0.0], [1, 200.0], [2, 150.0], [3, 125.0]]
    big = N.NetBuying()
    for m in range(390):
        big.update(10 + (m % 2) * 0.01, 1, m)
    pts = big.points(78)
    assert len(pts) <= 79 and pts[-1][0] == 389


def test_phi_matches_erf():
    xs = np.linspace(-4, 4, 41)
    want = [0.5 * (1 + math.erf(x / math.sqrt(2))) for x in xs]
    assert np.allclose(N._phi(xs), want, atol=2e-7)


def test_bvc_signs_follow_price_changes():
    C = np.array([[10.0, 10.1, 10.0, 10.0]])
    V = np.array([[100.0, 100.0, 100.0, 100.0]])
    s = N.bvc_signed(C, V, sigma=np.array([0.1]))
    assert s[0, 0] == 0 and s[0, 1] > 60 and s[0, 2] < -60 and s[0, 3] == 0
    assert N.net_ratio(s, V, 2)[0] == pytest.approx(s[0, 1] / 200)


def test_prev_sigma_uses_only_the_previous_day():
    C = np.array([[1.0, 2.0, 3.0], [1.0, 1.0, 1.0], [5.0, 50.0, 5.0]])
    ps = N.prev_sigma(C)
    assert np.isnan(ps[0]) and ps[1] == pytest.approx(0.0) and ps[2] == pytest.approx(0.0)
