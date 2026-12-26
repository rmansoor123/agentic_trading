import numpy as np
import pandas as pd
import pytest
from barstore.lab import trade_plans as P


def _w(bars):
    b = np.array(bars, float)
    return {k: pd.DataFrame({"X": b[:, i]}) for i, k in enumerate(("open", "high", "low", "close"))}


def _run(bars, side, stop=2.0, target=3.0, trail=False, days=3, signal=(0,)):
    w = _w(bars)
    s = pd.DataFrame({"X": [i in signal for i in range(len(bars))]})
    return P.simulate(w, s, pd.DataFrame({"X": [1.0] * len(bars)}), side, stop, target, trail, days)


FLAT = [100, 100.5, 99.5, 100]


@pytest.mark.parametrize("second,side,ret,how", [
    ([100, 104, 99.5, 103], 1, 0.03, "target"), ([100, 104, 97, 103], 1, -0.02, "stop"), ([95, 96, 94, 95], 1, -0.05, "stop"), ([105, 106, 104, 105], 1, 0.05, "target"),
    ([100, 100.5, 96, 97], -1, 0.03, "target"), ([100, 103, 96, 97], -1, -0.02, "stop"), ([106, 107, 105, 106], -1, -0.06, "stop")])
def test_how_a_trade_ends(second, side, ret, how):
    x = _run([FLAT, FLAT, second, FLAT, FLAT], side)
    assert len(x) == 1 and x["ret"][0] == pytest.approx(ret) and x["how"][0] == how and x["k"][0] == 2


def test_time_limit_uses_the_last_close_and_needs_room():
    assert _run([FLAT, FLAT, FLAT, [100, 102, 99, 101]], 1)["ret"][0] == pytest.approx(0.01)
    assert len(_run([FLAT, FLAT, FLAT], 1)) == 0


def test_a_trailing_stop_moves_only_after_the_close():
    x = _run([FLAT, [100, 110, 99, 110], [109, 109.5, 107, 107], FLAT], 1, target=None, trail=True)
    assert x["how"][0] == "stop" and x["ret"][0] == pytest.approx(0.08)
    y = _run([FLAT, [100, 101, 90, 90], [91, 93, 90.5, 93], FLAT], -1, target=None, trail=True)
    assert y["how"][0] == "stop" and y["ret"][0] == pytest.approx(0.08)


def test_one_open_trade_a_stock():
    x = _run([FLAT] * 9, 1, signal=(0, 1, 2, 3, 4))
    assert x["t"].tolist() == [0, 3]


def test_the_average_path_starts_at_the_next_open():
    w = _w([FLAT, [100, 105, 100, 105], [105, 111, 105, 110]])
    out = P.average_paths(w, pd.DataFrame({"X": [True] * 3}), 2)
    assert out[0, 1] == pytest.approx(0.05) and out[0, 2] == pytest.approx(0.10) and out[1, 1] == pytest.approx(110 / 105 - 1)
