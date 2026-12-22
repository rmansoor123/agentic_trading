import numpy as np
import pandas as pd
import pytest

from barstore.lab import long_signals as LS


def _sessions(start="2020-01-01", n=1500):
    return pd.bdate_range(start, periods=n).strftime("%Y-%m-%d").to_numpy()


def _earn(actuals, estimates, start="2020-02-03"):
    dates = pd.date_range(start, periods=len(actuals), freq="91D").strftime("%Y-%m-%d")
    return pd.DataFrame({"ticker": "AAA", "report_date": dates, "period_end": dates,
                         "timing": "before", "actual": actuals, "estimate": estimates})


def test_sue_is_the_yearly_change_over_its_own_past_spread():
    act = [1, 1, 1, 1, 1.1, 1.2, 1.1, 1.3, 1.2, 1.4, 1.2, 1.5, 2.5]
    ev = LS.earnings_history(_earn(act, [0.0] * len(act)), _sessions())
    change = pd.Series(act) - pd.Series(act).shift(4)
    expect = change.iloc[-1] / change.iloc[4:12].tail(8).std()
    assert ev["sue_yoy"].iloc[-1] == pytest.approx(expect)
    assert ev["sue_yoy"].iloc[:8].isna().all()        # needs 4 prior changes


def test_beat_streak_counts_consecutive_beats_and_resets_on_a_miss():
    ev = LS.earnings_history(_earn([2, 2, 2, 1, 2, 2], [1, 1, 1, 1.5, 1, 1]), _sessions())
    assert ev["beat_streak"].tolist() == [1, 2, 3, 0, 1, 2]


def test_short_interest_change_skips_splits_and_reads_from_availability():
    si = pd.DataFrame({"settlement_date": ["2021-01-15", "2021-01-29"],
                       "available_from": ["2021-01-27", "2021-02-10"], "ticker": "AAA",
                       "short_interest": [200.0, 400.0], "prev_short_interest": [100.0, 100.0],
                       "finra_days_to_cover": [2.0, 3.0], "split_flag": ["", "S"]})
    m = LS.short_interest_metrics(si)
    assert m["si_change"].iloc[0] == pytest.approx(np.log(2))
    assert np.isnan(m["si_change"].iloc[1])
    panel = pd.DataFrame({"ticker": "AAA", "date": ["2021-01-26", "2021-01-27", "2021-02-10"]})
    out = LS.carry(panel, m, ["days_to_cover"], LS.SI_CARRY_DAYS)
    assert np.isnan(out["days_to_cover"].iloc[0])     # not yet published
    assert out["days_to_cover"].tolist()[1:] == [2.0, 3.0]


def test_carry_expires_stale_values():
    ev = pd.DataFrame({"ticker": ["AAA"], "avail": ["2021-01-04"], "x": [1.0]})
    panel = pd.DataFrame({"ticker": "AAA", "date": ["2021-01-05", "2021-06-01"]})
    out = LS.carry(panel, ev, ["x"], 30)
    assert out["x"].iloc[0] == 1.0 and np.isnan(out["x"].iloc[1])


def test_combinations():
    p = pd.DataFrame({"date": "2021-01-04", "ticker": list("ABCD"),
                      "ret_5d": [-0.1, 0.0, 0.05, 0.1], "pct_52w": [0.1, 0.5, 0.9, 1.0],
                      "ind_mom_6_1": [0.2, 0.1, 0.0, -0.1],
                      "drawdown_from_high": [-0.3, -0.1, -0.2, 0.0],
                      "insider_buyers_90": [1, 0, 2, 0], "eps_surprise": [0.1, -0.1, 0.2, np.nan],
                      "rs_spy_126": [0.3, 0.1, 0.2, 0.0], "vol_percentile": [0.1, 0.9, 0.5, 0.3]})
    out = LS.add_combinations(p)
    assert out["dip_strong_ind"].idxmax() == 0          # biggest dip, strongest industry
    assert out["insider_dd"].isna().tolist() == [False, True, False, True]
    assert out["beat_oversold"].notna().tolist() == [True, False, True, False]
    assert out["quiet_strength"].idxmax() == 0


def test_registry_declares_the_preregistered_orientations():
    reg = LS.registry()
    assert len(reg) == 9
    assert reg.get("short_interest_change").orientation == -1
    assert reg.get("insider_buy_after_drop").orientation == -1
    assert reg.get("sue_yoy").orientation == 1
