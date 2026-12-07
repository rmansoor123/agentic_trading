import json
import math

import numpy as np
import pandas as pd
import pytest

from barstore.lab.lab_leads import (LAB_LEAD_COLUMNS, build_lab_leads, score_side,
                                    trade_levels)
from barstore.lab.live import LiveSignal
from barstore.leads import RiskBudget

REV1 = LiveSignal("reversal_1d", "price_volume", "ret_1d", -1, 5.0)
REV5 = LiveSignal("reversal_5d", "price_volume", "ret_5d", -1, 4.6)
EARN = LiveSignal("earnings_surprise", "earnings", "eps_surprise", 1, 4.3)


def _today(n=10):
    t = [f"T{i}" for i in range(n)]
    return pd.DataFrame({
        "ticker": t, "sector": ["Tech"] * 3 + ["Health"] * (n - 3),
        "close": 100.0, "atr_pct": 0.02, "dollar_volume": 5e6, "market_cap": 1e10,
        "ret_1d": np.linspace(-0.05, 0.05, n),          # T9 ran up most
        "ret_5d": np.linspace(-0.10, 0.10, n),
        "eps_surprise": np.linspace(0.2, -0.2, n),      # T9 missed most
    })


def test_score_short_side_prefers_the_names_the_signals_point_at():
    s = score_side(_today(), [REV1, REV5, EARN], "short", min_names=5)
    assert s["score"].idxmax() == 9 and s["score"].idxmin() == 0
    assert s.loc[9, "score"] == pytest.approx(1.0)
    ex = {e["signal"]: e["percentile"] for e in s.loc[9, "explain"]}
    assert ex == {"reversal_1d": 0.1, "reversal_5d": 0.1, "earnings_surprise": 0.1}


def test_family_cap_weights_families_not_signals():
    today = _today()
    today["eps_surprise"] = np.linspace(-0.2, 0.2, 10)   # earnings now favours T0
    s = score_side(today, [REV1, REV5, EARN], "short", min_names=5)
    # price family -> T9 strongest, earnings family -> T0 strongest: equal family weight
    assert s.loc[9, "score"] == pytest.approx(s.loc[0, "score"])


def test_more_than_half_missing_is_skipped():
    today = _today()
    today.loc[3, ["ret_1d", "ret_5d"]] = np.nan          # 2 of 3 missing
    today.loc[4, "eps_surprise"] = np.nan                # 1 of 3 missing
    s = score_side(today, [REV1, REV5, EARN], "short", min_names=5)
    assert math.isnan(s.loc[3, "score"]) and not math.isnan(s.loc[4, "score"])


def test_trade_levels_mirror_for_shorts():
    assert trade_levels(100.0, 2.0, "long", 1.0, 3.0) == (98.0, 106.0)
    assert trade_levels(100.0, 2.0, "short", 1.0, 3.0) == (102.0, 94.0)


def test_build_lab_leads_shapes_caps_and_flags():
    live = {(b, s): [] for b in range(2, 8) for s in ("long", "short")}
    live[(2, "short")] = [REV1, REV5, EARN]
    live[(3, "long")] = [LiveSignal("follow", "price_volume", "ret_1d", 1, 3.1)]
    out = build_lab_leads(_today(), live, "2026-12-04", "2026-12-03:abcd1234",
                          RiskBudget(max_per_sector=2), top_n=5, min_names=5)
    assert list(out.columns) == LAB_LEAD_COLUMNS
    short2 = out[(out["bucket"] == 2) & (out["side"] == "short")]
    assert len(short2) == 4                              # 2 Health (T9, T8) + 2 Tech (T2, T1)
    assert short2["ticker"].iloc[0] == "T9"
    r = short2.iloc[0]
    assert r["direction"] == "short" and r["source"] == "lab" and r["setup"] == "lab_short"
    assert r["stop"] > r["entry"] > r["target"]
    assert r["hold_bars"] == 2 and r["lab_version"] == "2026-12-03:abcd1234"
    assert r["rr"] == pytest.approx(3.0)                 # bucket 2 bands (1.0, 1.5*2)
    assert {e["signal"] for e in json.loads(r["signals"])} == \
        {"reversal_1d", "reversal_5d", "earnings_surprise"}
    # rationale shows side-oriented strength (short: 1 - percentile); signals JSON stays raw
    assert "reversal_1d 90%" in r["rationale"]
    assert json.loads(r["signals"])[0]["percentile"] == pytest.approx(0.1)
    long3 = out[(out["bucket"] == 3) & (out["side"] == "long")]
    assert "follow 100%" in long3[long3["ticker"] == "T9"]["rationale"].iloc[0]
    assert json.loads(r["disagree"]) == ["b3 long"]      # T9 is also a bucket-3 long
    assert (short2.groupby("sector").size() <= 2).all()
    assert out[(out["bucket"] == 4)].empty               # no live signal there


def test_no_live_signals_gives_an_empty_frame_with_columns():
    live = {(b, s): [] for b in range(2, 8) for s in ("long", "short")}
    out = build_lab_leads(_today(), live, "2026-12-04", "v", RiskBudget(), min_names=5)
    assert out.empty and list(out.columns) == LAB_LEAD_COLUMNS


def test_missing_column_is_all_nan_and_does_not_raise(caplog):
    ghost = LiveSignal("ghost", "other", "no_such_col", 1, 3.0)
    s = score_side(_today(), [REV1, REV5, ghost], "short", min_names=5)
    assert s["score"].notna().all()
    assert "no_such_col" in caplog.text
    live = {(2, "short"): [REV1, ghost]}
    out = build_lab_leads(_today(), live, "d", "v", RiskBudget(), min_names=5)
    assert not out.empty


def test_min_names_floor_blanks_thin_signals():
    today = _today()
    today.loc[3:, "ret_1d"] = np.nan                     # only 3 values left
    thin = score_side(today, [REV1], "short")
    assert thin["score"].isna().all()
    assert score_side(today, [REV1], "short", min_names=3)["score"].notna().sum() == 3


def test_duplicate_tickers_do_not_distort_scores():
    today = _today()
    dup = pd.concat([today, today.iloc[[9]]], ignore_index=True)
    live = {(2, "short"): [REV1, REV5, EARN]}
    a = build_lab_leads(today, live, "d", "v", RiskBudget(), min_names=5)
    b = build_lab_leads(dup, live, "d", "v", RiskBudget(), min_names=5)
    assert a["strength"].iloc[0] == pytest.approx(b["strength"].iloc[0])
    assert b["ticker"].is_unique


def test_short_target_never_falls_below_a_tenth_of_entry():
    # 10 ATR of 15% = 150% of price: the raw target would be negative
    stop, target = trade_levels(8.31, 0.15 * 8.31, "short", 2.0, 10.0)
    assert stop == pytest.approx(8.31 + 2.0 * 0.15 * 8.31)
    assert target == pytest.approx(0.831)


def test_floored_target_reports_the_real_reward_and_rr():
    today = _today()
    today["atr_pct"] = 0.15
    out = build_lab_leads(today, {(2, "short"): [REV1]}, "2026-12-04", "v", RiskBudget(),
                          levels={2: (2.0, 10.0)}, min_names=5)
    r = out.iloc[0]
    assert r["target"] == pytest.approx(10.0)
    assert r["reward_per_share"] == pytest.approx(90.0)
    assert r["reward_atr"] == pytest.approx(90.0 / 15.0)
    assert r["rr"] == pytest.approx(90.0 / 30.0)


def test_source_tag_names_the_universe():
    out = build_lab_leads(_today(), {(2, "short"): [REV1]}, "2026-12-04", "v", RiskBudget(),
                          min_names=5, source="lab_large")
    assert set(out["source"]) == {"lab_large"}
