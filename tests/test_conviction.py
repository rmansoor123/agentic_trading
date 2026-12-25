import json

import numpy as np
import pandas as pd
import pytest

from barstore import conviction as cv


def _lead(**kw):
    base = dict(ticker="AAA", side="long", bucket=2, source="legacy", setup="oversold_bounce",
                strength=0.8, signals="", risk_atr=1.0, atr_pct=0.03, dollar_volume=50e6,
                hold_bars=np.nan)
    base.update(kw)
    return base


def _ctx(**kw):
    base = dict(as_of="2026-12-16", record=cv.setup_record(pd.DataFrame(), "2026-12-16"),
                insider_buyers=set(), earnings_last={}, earnings_next={}, regime="up")
    base.update(kw)
    return cv.Context(**base)


def test_kind_names_the_evidence():
    assert cv.kind_of("lab") == "tested" and cv.kind_of("lab_large") == "tested"
    assert cv.kind_of("legacy") == "setup" and cv.kind_of("screen_insider") == "screen"


def test_tiers():
    assert [cv.tier_of(x) for x in (85, 70, 69, 50, 49, 0)] == \
        ["High", "High", "Medium", "Medium", "Low", "Low"]


def test_setup_record_uses_only_earlier_leads_and_the_hold_return_when_there():
    o = pd.DataFrame({
        "as_of": ["2026-12-01"] * 40 + ["2026-12-16"] * 5,
        "source": "legacy", "bucket": 4, "setup": "base_breakout", "direction": "long",
        "excess_hold": [np.nan] * 45, "excess_5d": [0.02] * 40 + [-0.5] * 5,
    })
    rec = cv.setup_record(o, "2026-12-16")
    r = rec[("legacy", 4, "base_breakout", "long")]
    assert r == (40, pytest.approx(0.02), 5)           # same-day rows are not yet known


def _outcomes(bucket, n21, n=60, source="legacy"):
    return pd.DataFrame({"as_of": "2026-11-01", "source": source, "bucket": bucket, "setup": "x",
                         "direction": "long", "excess_hold": np.nan, "excess_5d": 0.01,
                         "excess_10d": -0.01, "excess_21d": [-0.04] * n21 + [np.nan] * (n - n21)})


@pytest.mark.parametrize("bucket,n21,want", [
    (6, 60, (60, -0.04, 21)),          # judged on a month, not its first week
    (6, 29, (60, -0.01, 10)),          # too few that old: the next longest, never a mix
    (4, 40, (40, -0.04, 21)),
    (2, 60, (60, 0.01, 5)),            # short holds unchanged
])
def test_long_holds_are_judged_on_a_month(bucket, n21, want):
    rec = cv.setup_record(_outcomes(bucket, n21), "2026-12-16")[("legacy", bucket, "x", "long")]
    assert rec == (want[0], pytest.approx(want[1]), want[2])


def test_score_parts_and_scale():
    leads = pd.DataFrame([_lead()])
    out = cv.score(leads, _ctx())
    parts = json.loads(out["conviction_parts"].iloc[0])
    assert parts["evidence"] == 12.0                # setup with too little record
    assert parts["strength"] == 20.0
    assert parts["agreement"] == 0 and parts["conflicts"] == 0
    assert parts["fit"] == 10                       # liquid, sane stop, with the market
    total = 12 + 20 + 0 + 0 + 10
    assert out["conviction"].iloc[0] == round(100 * total / 85)
    assert out["tier"].iloc[0] == cv.tier_of(out["conviction"].iloc[0])


def test_tested_signal_with_a_good_record_outranks_a_losing_setup():
    o = pd.DataFrame({"as_of": "2026-12-01", "source": ["lab"] * 40 + ["legacy"] * 40,
                      "bucket": [2] * 40 + [5] * 40,
                      "setup": ["lab_short"] * 40 + ["composite_position"] * 40,
                      "direction": ["short"] * 40 + ["long"] * 40,
                      "excess_hold": [0.03] * 40 + [-0.03] * 40, "excess_5d": np.nan})
    ctx = _ctx(record=cv.setup_record(o, "2026-12-16"), regime="down")
    leads = pd.DataFrame([_lead(ticker="S", side="short", source="lab", setup="lab_short"),
                          _lead(ticker="L", bucket=5, setup="composite_position")])
    out = cv.score(leads, ctx).set_index("ticker")
    ev = {t: json.loads(p)["evidence"] for t, p in out["conviction_parts"].items()}
    assert ev["S"] == 30.0 and ev["L"] == 9.0
    assert out.loc["S", "conviction"] > out.loc["L", "conviction"]


def test_agreement_counts_engines_not_lists_plus_families_insiders_and_earnings():
    sig = json.dumps([{"signal": "reversal_1d", "family": "price_volume", "percentile": 0.02},
                      {"signal": "earnings_surprise", "family": "earnings", "percentile": 0.05},
                      {"signal": "max_daily_return", "family": "lottery", "percentile": 0.5}])
    leads = pd.DataFrame([
        _lead(ticker="X", side="short", source="lab", setup="lab_short", signals=sig),
        # the same engine on another bucket and the large-cap list: not independent
        _lead(ticker="X", side="short", source="lab", setup="lab_short", bucket=3, signals=sig),
        _lead(ticker="X", side="short", source="lab_large", setup="lab_short", signals=sig),
        _lead(ticker="Y", side="long"),
        _lead(ticker="Y", side="long", source="screen_insider", setup="insider_buying"),
    ])
    ctx = _ctx(insider_buyers={"Y"}, earnings_last={"X": ("2026-12-10", -0.2), "Y": ("2026-12-10", 0.1)})
    out = cv.score(leads, ctx)
    px = json.loads(out["conviction_parts"].iloc[0])
    # no other engine (0), and for a tested lead kinds of data and a fresh miss add nothing
    assert px["agreement"] == 0
    py = json.loads(out["conviction_parts"].iloc[3])
    assert py["agreement"] == 16                     # a screen agrees (+5), insider (+6), beat (+5)


def test_conflicts_opposite_side_earnings_ahead_and_deal_like_calm():
    leads = pd.DataFrame([
        _lead(ticker="Z", side="long", bucket=4, hold_bars=21),
        _lead(ticker="Z", side="short", source="lab", setup="lab_short"),
        _lead(ticker="Q", atr_pct=0.004),
    ])
    ctx = _ctx(earnings_next={"Z": "2026-12-28"})
    out = cv.score(leads, ctx)
    p = [json.loads(x)["conflicts"] for x in out["conviction_parts"]]
    assert p[0] == -15                               # opposite side (-10) + earnings (-5)
    assert p[1] == -10                               # 2-day hold: earnings is after it
    assert p[2] == -10                               # barely moving: likely a pending deal


def test_fit_rewards_liquidity_sane_stops_and_going_with_the_market():
    leads = pd.DataFrame([_lead(dollar_volume=2e6, risk_atr=5.0, side="long")])
    p = json.loads(cv.score(leads, _ctx(regime="down"))["conviction_parts"].iloc[0])
    assert p["fit"] == 0
    p = json.loads(cv.score(leads.assign(dollar_volume=8e6), _ctx(regime=None))
                   ["conviction_parts"].iloc[0])
    assert p["fit"] == 1 + 2                         # some liquidity, unknown regime


def test_empty_leads_keep_the_columns():
    out = cv.score(pd.DataFrame(columns=list(_lead())), _ctx())
    assert {"conviction", "tier", "conviction_parts"} <= set(out.columns) and out.empty


def test_two_price_families_are_one_kind_of_data():
    sig = json.dumps([{"signal": "reversal_1d", "family": "price_volume", "percentile": 0.01},
                      {"signal": "max_daily_return", "family": "lottery", "percentile": 0.02}])
    out = cv.score(pd.DataFrame([_lead(side="short", source="lab", setup="lab_short",
                                       signals=sig)]), _ctx())
    assert json.loads(out["conviction_parts"].iloc[0])["agreement"] == 0


def _sig(price, earnings):
    return json.dumps([{"signal": "reversal_1d", "family": "price_volume", "percentile": price},
                       {"signal": "earnings_surprise", "family": "earnings", "percentile": earnings}])


def test_tested_longs_on_a_list_score_alike_and_extras_become_notes():
    row = dict(source="lab", setup="lab_long", hold_bars=2)
    leads = pd.DataFrame([_lead(ticker="A", strength=0.99, **row),
                          _lead(ticker="B", strength=0.85, atr_pct=0.004, dollar_volume=1e6, **row)])
    ctx = _ctx(insider_buyers={"A"}, earnings_last={"A": ("2026-12-10", 0.1)}, earnings_next={"B": "2026-12-17"})
    out = cv.score(leads, ctx)
    a, b = (json.loads(x) for x in out["conviction_parts"])
    assert out["conviction"].tolist() == [round(100 * (24 + 22.5) / 68)] * 2
    assert "fit" not in a and a["agreement"] == 0 and a["version"] == cv.SCORE_VERSION
    assert a["notes"] == [] and b["conflicts"] == 0 and len(b["notes"]) == 2 and "2026-12-17" in b["notes"][0]


def test_tested_shorts_are_ordered_by_strength():
    row = dict(side="short", source="lab", setup="lab_short")
    leads = pd.DataFrame([_lead(ticker="A", strength=1.0, signals=_sig(0.01, 0.02), **row),
                          _lead(ticker="B", strength=0.8, signals=_sig(0.01, 0.5), **row),
                          _lead(ticker="B", side="long")])
    out = cv.score(leads, _ctx())
    a, b = (json.loads(x) for x in out["conviction_parts"][:2])
    assert (a["strength"], a["agreement"], a["conflicts"]) == (25, 0, 0)
    assert (b["strength"], b["agreement"], b["conflicts"]) == (20, 0, -10)
    assert out["conviction"].iloc[0] == round(100 * 49 / 68)


def test_version_of_old_rows_is_one():
    assert [cv.version_of(x) for x in ('{"fit": 1}', '{"version": 2}', "", None, np.nan)] == [1, 2, 1, 1, 1]
