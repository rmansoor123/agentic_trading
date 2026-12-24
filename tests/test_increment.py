import numpy as np
import pandas as pd
import pytest

from barstore.lab import increment as I
from barstore.lab.lab_leads import score_side
from barstore.lab.live import LiveSignal
from barstore.lab.registry import Signal

CAND = Signal("cand", "combo", 1, "x", "")


def _panel(effect_of, dates=40, names=300, seed=0):
    r = np.random.default_rng(seed)
    p = pd.DataFrame({"date": np.repeat(pd.bdate_range("2024-01-01", periods=dates).strftime("%Y-%m-%d"), names),
                      "ticker": np.tile([f"T{i}" for i in range(names)], dates),
                      "c": r.normal(size=dates * names), "z": r.normal(size=dates * names)})
    p["x"] = p["c"] + p["z"]
    p["w_fwd_2"] = 0.01 * p[effect_of] + r.normal(scale=0.01, size=len(p))
    return p


def test_edge_that_only_repeats_the_control_disappears():
    copy, own = _panel("c"), _panel("z")
    kept = I.controlled_short(own, CAND, I.mean_rank(own, ["c"]), 2).mean()
    gone = I.controlled_short(copy, CAND, I.mean_rank(copy, ["c"]), 2).mean()
    raw = I.controlled_short(copy, CAND, pd.Series(np.random.default_rng(1).random(len(copy))), 2).mean()
    assert kept > 0.008 and raw > 0.005 and gone < raw / 3


def test_a_missing_forward_return_does_not_change_who_is_picked():
    p = _panel("z", dates=1)
    base = I.controlled_short(p, CAND, I.mean_rank(p, ["c"]), 2)
    q = p.copy()
    mid = q["x"].rank(pct=True).between(0.45, 0.55)
    q.loc[mid, "w_fwd_2"] = np.nan
    assert len(base) == 1 and I.controlled_short(q, CAND, I.mean_rank(q, ["c"]), 2).notna().all()
    assert I.list_return(p, I.short_score(p, [CAND]), 2).iloc[0] == \
        pytest.approx(I.list_return(q, I.short_score(q, [CAND]), 2).iloc[0])


def test_short_score_matches_the_live_lead_builder():
    p = _panel("z", dates=2)
    p.loc[p.index[::7], "c"] = np.nan
    p.loc[p.index[::11], ["x", "z"]] = np.nan
    spec = [("a", "f1", 1, "x"), ("b", "f1", -1, "z"), ("d", "f2", 1, "c")]
    got = I.short_score(p, [Signal(n, {"f1": "earnings", "f2": "combo"}[f], o, c, "") for n, f, o, c in spec])
    for _, g in p.groupby("date"):
        want = score_side(g, [LiveSignal(n, f, c, o, 3.0) for n, f, o, c in spec], "short")["score"]
        pd.testing.assert_series_equal(got.loc[g.index], want, check_names=False)


def test_top_n_respects_the_sector_cap():
    p = pd.DataFrame({"date": "2024-01-01", "w_fwd_2": [1.0, 2.0, 3.0, 4.0]})
    got = I.top_n_return(p, pd.Series([4.0, 3, 2, 1]), pd.Series(["A", "A", "A", "B"]), 2, n=3, per_sector=2)
    assert got.iloc[0] == pytest.approx((1 + 2 + 4) / 3)
