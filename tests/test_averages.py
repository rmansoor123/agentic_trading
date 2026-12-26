import numpy as np
import pandas as pd
import pytest

from barstore import averages as A


def _w(close, wide=0.0):
    c = pd.DataFrame({"A": np.asarray(close, float)}, index=pd.bdate_range("2024-01-01", periods=len(close)).strftime("%Y-%m-%d"))
    return {"close": c, "open": c, "high": c * (1 + wide), "low": c * (1 - wide)}


def _hit(w, f=A.setups):
    ok = w["close"].notna()
    return {k: bool(v["A"].iloc[-1]) for k, v in f(w, ok).items()}


UP, DOWN = 50 * 1.003 ** np.arange(400), 50 * 0.997 ** np.arange(400)


def test_a_steady_trend_lines_up_all_eight_averages_and_its_mirror():
    up, down = _hit(_w(UP)), _hit(_w(DOWN))
    assert up["lined_up", 1] and not up["lined_up", -1] and down["lined_up", -1] and not down["lined_up", 1]
    assert not any(up[k, -1] for k in ("dip", "early_turn", "big_cross", "snap_back", "coiled"))


def test_a_dip_that_holds_the_20_day():
    w = _w(UP)
    w["low"].iloc[-1] = UP[-1] * 0.95
    assert _hit(w)["dip", 1] and not _hit(_w(UP))["dip", 1]


def test_a_shakeout_under_the_60_day():
    c = UP.copy()
    c[-3:-1] *= 0.85
    assert _hit(_w(c))["shakeout", 1]
    c[-1] *= 0.85                                               # still under it
    assert not _hit(_w(c))["shakeout", 1]


def test_an_early_turn_after_a_downtrend():
    c = np.concatenate([DOWN[:380], DOWN[379] * 1.011 ** np.arange(1, 21)])
    days = [i for i in range(383, 400) if _hit(_w(c[:i + 1]))["early_turn", 1]]
    assert 1 <= len(days) <= 3 and days == list(range(days[0], days[0] + len(days)))
    assert not _hit(_w(DOWN))["early_turn", 1]


def test_snap_back_and_coiled():
    c = UP.copy()
    c[-1] *= 0.90
    assert _hit(_w(c, wide=0.005))["snap_back", 1]
    flat = np.full(400, 50.0) + 0.05 * np.sin(np.arange(400))
    flat[-1] = 52
    hit = _hit(_w(flat))
    assert hit["coiled", 1] and not hit["coiled", -1]


def test_big_cross_lasts_five_sessions():
    c = np.concatenate([DOWN[:300], DOWN[299] * 1.01 ** np.arange(1, 101)])
    days = [i for i in range(300, 400) if _hit(_w(c[:i + 1]))["big_cross", 1]]
    assert len(days) == 5


def test_crossing_and_holding_one_average():
    c = np.concatenate([DOWN[:380], [DOWN[379] * 1.5]])
    t = _hit(_w(c), A.turns)
    assert t["cross 20", 1] and t["cross 180", 1] and not t["cross 20", -1]
    w = _w(UP)
    w["low"].iloc[-1] = UP[-1] * 0.95
    t = _hit(w, A.turns)
    assert t["bounce 20", 1] and not t["bounce 180", 1]


def test_only_eligible_stocks_and_nothing_from_the_future():
    rng = np.random.default_rng(1)
    c = 50 * np.exp(np.cumsum(rng.normal(0, 0.02, 420)))
    full, cut = _w(c, 0.01), _w(c[:400], 0.01)
    for f in (A.setups, A.turns):
        a, b = f(full, full["close"].notna()), f(cut, cut["close"].notna())
        for k in b:
            assert a[k]["A"].iloc[:400].tolist() == b[k]["A"].tolist(), k
        assert not any(v.to_numpy().any() for v in f(cut, cut["close"].isna()).values())


def test_every_setup_has_words_and_a_result_on_both_sides():
    keys = {k for k, _ in A.setups(_w(UP), _w(UP)["close"].notna())}
    assert keys == set(A.WORDS) == set(A.ORDER) and set(A.TESTED) == {f"ma_{k}_{s}" for k in keys for s in ("buy", "short")}


def test_the_latest_row_for_the_page():
    w = _w(UP) | {"raw_close": _w(UP)["close"], "volume": _w(UP)["close"] * 0 + 1e7}
    x, today = A.latest(w)
    assert x.loc["A", "a5"] < x.loc["A", "a252"] and bool(today["lined_up", 1]["A"]) and not bool(today["lined_up", -1]["A"])
