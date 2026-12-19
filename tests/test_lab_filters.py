import numpy as np
import pandas as pd

from barstore.lab.filters import filtered_short_leg, leader_mask
from barstore.lab.legs import leg_series


def _panel():
    d = ["2024-01-02"] * 10
    return pd.DataFrame({"date": d, "ticker": [f"T{i}" for i in range(10)],
                         "w_fwd_5": [0.10, -0.05, 0, 0, 0, 0, 0, 0, 0, 0.05],
                         "rs_spy_63": np.arange(10.0), "leader_dd": [np.nan] * 10})


def test_no_exclusion_matches_the_lab_short_leg():
    p = _panel()
    ranks = pd.Series(np.linspace(0.1, 1.0, 10))
    base = leg_series(p, ranks, 5)["short"]
    f = filtered_short_leg(p, ranks, 5, pd.Series(False, index=p.index))
    assert np.isclose(base.iloc[0], f.iloc[0])


def test_excluding_a_bottom_name_changes_the_leg():
    p = _panel()
    ranks = pd.Series(np.linspace(0.1, 1.0, 10))          # T0, T1 are the bottom fifth
    ex = pd.Series([True] + [False] * 9)                    # drop T0 (it rallied 10%)
    f = filtered_short_leg(p, ranks, 5, ex)
    bench = p["w_fwd_5"].mean()
    assert np.isclose(f.iloc[0], -(-0.05 - bench))


def test_leader_mask_top_decile_rs():
    m = leader_mask(_panel())
    assert m.tolist() == [False] * 9 + [True]
