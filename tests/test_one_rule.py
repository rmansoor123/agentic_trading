"""One trade, one result: every part of the platform that follows a trade must agree with the engine."""
import numpy as np
import pandas as pd
import pytest

from barstore.lab import engine as E
from test_lab_engine import market


def rough(seed, days=70):
    """One stock with gaps, halts and wild days."""
    g = np.random.default_rng(seed); w = {k: v[-days:] for k, v in market(days=days + 30, stocks=1, seed=seed, vol=.03).items()}
    jump = np.where(g.random((days, 1)) < .15, np.exp(g.normal(0, .08, (days, 1))), 1.0); w["open"] = w["open"] * jump
    w["high"], w["low"] = np.maximum(w["high"], w["open"]), np.minimum(w["low"], w["open"])
    out = g.random(days) < .05; out[:2] = False
    for k in ("open", "high", "low", "close"):
        w[k][out] = np.nan
    return w


def engine_trade(w, side, days, stop=None, target=None):
    """Signal on day 0, bought on day 1."""
    s = np.zeros(w["close"].shape, bool); s[0] = True; e = w["open"][1, 0]
    x = E.Exit(days=days, stop_at=None if stop is None else np.full(s.shape, stop), target=None if target is None else side * (target - e) / (side * (e - stop)))
    return E.simulate(w, s, side, out=x, cost=0).iloc[0]


CASES = [(seed, side, days) for seed in range(60) for side in (1, -1) for days in (10, 21, 66)]


@pytest.mark.parametrize("seed,side,days", CASES)
def test_the_single_trade_form_is_the_engine(seed, side, days):
    w = rough(seed); e = w["open"][1, 0]; stop, target = e * (1 - side * .06), e * (1 + side * .09); o, h, l, c = (w[k][1:, 0] for k in ("open", "high", "low", "close"))
    for a, b in ((stop, target), (stop, None), (None, None)):
        z, x = engine_trade(w, side, days, a, b), E.walk(o, h, l, c, side, days, a, b)
        assert (z["how"], z["leave"] - z["enter"], bool(z["opened"])) == (x.how, x.k, x.opened) and z["got"] == pytest.approx(x.price)
