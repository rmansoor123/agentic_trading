import numpy as np
import pandas as pd
import pytest

from barstore.ledger import (JOURNAL_COLUMNS, OUTCOME_COLUMNS, decay_by_horizon, evaluate,
                             journal_leads, normalize_journal)


def _bars(closes, start="2024-01-01"):
    """Each bar opens at the previous close, so a day's move shows in its return."""
    d = pd.bdate_range(start, periods=len(closes)).strftime("%Y-%m-%d")
    c = np.asarray(closes, dtype=float)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"date": d, "open": o, "high": np.maximum(o, c) * 1.001,
                         "low": np.minimum(o, c) * 0.999, "close": c, "volume": 1e6})


def _lead(direction, source, hold_bars, stop, target):
    return pd.DataFrame([{"as_of": "2024-01-01", "regime": None, "bucket": 2,
                          "bucket_name": "x", "ticker": "A", "sector": "Tech",
                          "setup": f"lab_{direction}", "direction": direction,
                          "strength": 0.9, "entry": 100.0, "stop": stop, "target": target,
                          "rr": 3.0, "risk_atr": 1.0, "reward_atr": 3.0, "atr_pct": 0.02,
                          "dollar_volume": 1e7, "market_cap": 1e10, "source": source,
                          "lab_version": "v1", "hold_bars": hold_bars,
                          "signals": "[]"}])


def test_journal_carries_provenance_and_defaults_legacy():
    j = journal_leads(_lead("short", "lab", 2, 103.0, 91.0), "2024-01-02", "abc")
    assert list(j.columns) == JOURNAL_COLUMNS
    assert j.loc[0, "source"] == "lab" and j.loc[0, "hold_bars"] == 2
    legacy = _lead("long", "lab", 2, 97.0, 109.0).drop(columns=["source"])
    assert journal_leads(legacy, "2024-01-02")["source"].iloc[0] == "legacy"


def test_normalize_old_journal_rows():
    old = pd.DataFrame([{"as_of": "2024-01-01", "ticker": "A", "bucket": 2, "setup": "x",
                         "direction": "long", "entry": 1.0, "stop": 0.9, "target": 1.2}])
    n = normalize_journal(old)
    assert n["source"].iloc[0] == "legacy" and np.isnan(n["hold_bars"].iloc[0])


def test_short_outcomes_are_scored_in_the_trade_direction():
    closes = [100, 98, 96, 95, 94, 94] + [94] * 70         # the stock falls 6%
    spy = _bars([100] * 6 + [100] * 70)                    # SPY flat
    j = journal_leads(_lead("short", "lab", 2, 103.0, 91.0), "2024-01-02")
    out = evaluate(j, {"A": _bars(closes)}, benchmark=spy)
    r = out.iloc[0]
    assert r["source"] == "lab"
    assert r["fwd_1d"] == pytest.approx(0.02)              # entry 01-02 open 100, close 98
    assert r["excess_1d"] == pytest.approx(0.02)           # SPY flat
    assert r["bars_held"] == 2                             # horizon exit at hold_bars
    assert r["exit_reason"] == "horizon" and r["r_multiple"] > 0
    assert list(out.columns) == OUTCOME_COLUMNS


def test_long_outcomes_unchanged():
    closes = [100, 102, 104] + [104] * 71                  # entry 01-02 open 100, close 102
    spy = _bars([100] * 74)
    j = journal_leads(_lead("long", "legacy", np.nan, 97.0, 109.0), "2024-01-02")
    r = evaluate(j, {"A": _bars(closes)}, benchmark=spy).iloc[0]
    assert r["fwd_1d"] == pytest.approx(0.02) and r["excess_1d"] == pytest.approx(0.02)


def test_decay_groups_by_any_column():
    o = pd.DataFrame({"book": ["lab:b2:short", "legacy:b2:long"], "bucket": [2, 2],
                      **{f"fwd_{h}d": [0.01, -0.01] for h in (1, 3, 5, 10, 21, 63)}})
    d = decay_by_horizon(o, by="book")
    assert set(d["book"]) == {"lab:b2:short", "legacy:b2:long"}


from barstore.ledger import simulate_trade  # noqa: E402


def _short_bars(path):
    return _bars(path)


def test_short_stop_is_minus_one_r():
    # entry 100 (open of 01-02), stop 103: bar 2 trades up through it
    b = _short_bars([100, 100, 104, 104, 104])
    t = simulate_trade(b, "2024-01-01", 100.0, 103.0, 91.0, "short", 5)
    assert t.exit_reason == "stop"
    assert t.r_multiple == pytest.approx(-1.0)
    assert t.realized_return == pytest.approx(1 - 103 / 100)


def test_short_target_is_rr_r():
    b = _short_bars([100, 100, 90, 90, 90])
    t = simulate_trade(b, "2024-01-01", 100.0, 103.0, 91.0, "short", 5)
    assert t.exit_reason == "target"
    assert t.r_multiple == pytest.approx(3.0)


def test_short_horizon_realized_return():
    b = _short_bars([100, 100, 98, 96, 96])
    t = simulate_trade(b, "2024-01-01", 100.0, 103.0, 91.0, "short", 3)
    assert t.exit_reason == "horizon"
    assert t.realized_return == pytest.approx(1 - 96 / 100)


def test_long_stop_and_target_unchanged():
    t = simulate_trade(_bars([100, 100, 96, 96]), "2024-01-01", 100.0, 97.0, 109.0, "long", 3)
    assert t.exit_reason == "stop" and t.r_multiple == pytest.approx(-1.0)
    t = simulate_trade(_bars([100, 100, 110, 110]), "2024-01-01", 100.0, 97.0, 109.0, "long", 3)
    assert t.exit_reason == "target" and t.r_multiple == pytest.approx(3.0)


def test_short_evaluate_exact_realized_return_and_nan_direction_is_long():
    closes = [100, 98, 96, 95, 94, 94] + [94] * 70
    j = journal_leads(_lead("short", "lab", 2, 103.0, 91.0), "2024-01-02")
    r = evaluate(j, {"A": _bars(closes)}).iloc[0]
    assert r["realized_return"] == pytest.approx(1 - 96 / 100)
    assert r["r_multiple"] == pytest.approx(4 / 3)
    j2 = journal_leads(_lead("long", "lab", 2, 97.0, 109.0), "2024-01-02")
    j2["direction"] = np.nan
    assert evaluate(j2, {"A": _bars(closes)}).iloc[0]["direction"] == "long"


def test_fwd_hold_is_the_stop_free_return_over_hold_bars_in_trade_direction():
    closes = [100, 98, 96, 95, 94, 94] + [94] * 70
    spy = _bars([100, 101, 102] + [102] * 73)              # SPY +2% over the 2-bar hold
    j = journal_leads(_lead("short", "lab", 2, 97.0, 91.0), "2024-01-02")   # stop 97 < entry: stopped at once
    r = evaluate(j, {"A": _bars(closes)}, benchmark=spy).iloc[0]
    assert r["fwd_hold"] == pytest.approx(-(96 / 100 - 1))    # close[2] = 96, entry open 100
    assert r["excess_hold"] == pytest.approx(0.02 - (-0.04))  # short: spy_fwd - raw_fwd
    cols = list(OUTCOME_COLUMNS)
    assert cols.index("fwd_hold") == cols.index("excess_63d") + 1
    assert cols.index("excess_hold") == cols.index("fwd_hold") + 1


def test_fwd_hold_nan_for_legacy_rows_and_incomplete_windows():
    closes = [100, 98, 96, 95, 94, 94] + [94] * 70
    legacy = journal_leads(_lead("long", "legacy", np.nan, 97.0, 109.0), "2024-01-02")
    r = evaluate(legacy, {"A": _bars(closes)}, benchmark=_bars([100] * 76)).iloc[0]
    assert np.isnan(r["fwd_hold"]) and np.isnan(r["excess_hold"])
    young = journal_leads(_lead("short", "lab", 5, 103.0, 91.0), "2024-01-02")
    r = evaluate(young, {"A": _bars([100, 99, 98])}).iloc[0]   # only 2 forward bars
    assert np.isnan(r["fwd_hold"]) and np.isnan(r["excess_hold"])


from barstore.ledger import rebase_levels  # noqa: E402


def _splits(rows):
    return pd.DataFrame(rows, columns=["ticker", "ex_date", "type", "value"])


def test_rebase_halves_levels_for_a_split_after_as_of():
    j = journal_leads(_lead("long", "lab", 2, 97.0, 109.0), "2024-01-02")
    out = rebase_levels(j, _splits([["A", "2024-01-10", "split", 2.0],
                                    ["A", "2024-01-05", "dividend", 0.5],
                                    ["B", "2024-01-10", "split", 4.0]]))
    assert out.loc[0, ["entry", "stop", "target"]].tolist() == [50.0, 48.5, 54.5]
    assert j.loc[0, "entry"] == 100.0                          # input untouched


def test_rebase_ignores_splits_on_or_before_as_of():
    j = journal_leads(_lead("long", "lab", 2, 97.0, 109.0), "2024-01-02")
    out = rebase_levels(j, _splits([["A", "2024-01-01", "split", 2.0],
                                    ["A", "2023-06-01", "split", 3.0]]))
    assert out.loc[0, ["entry", "stop", "target"]].tolist() == [100.0, 97.0, 109.0]


# ---- trade simulation on split-only bars; horizon returns on total-return bars ----
from barstore.adjust.engine import adjust_bars  # noqa: E402

_DATES = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05",
          "2024-01-08"]


def _ohlc(rows):
    return pd.DataFrame([{"date": d, "open": o, "high": h, "low": lo, "close": c,
                          "volume": 1e6} for d, (o, h, lo, c) in zip(_DATES, rows)])


def _long_lead(entry, stop, target, hold=5):
    j = journal_leads(_lead("long", "lab", hold, stop, target), "2024-01-02")
    j["entry"] = entry
    return j


def test_dividend_after_as_of_does_not_stop_out_the_trade():
    # As traded: entry 100 on 01-02, the stock never trades below 93.5; stop 92.
    raw = _ohlc([(100, 100.1, 99.9, 100), (100, 101, 99.5, 100.5),
                 (100.5, 101.5, 100, 101), (101, 102, 100.5, 102),
                 (94, 95, 93.5, 94.5),                        # ex 10.2 dividend 01-05
                 (94.5, 95.5, 94, 95)])
    actions = pd.DataFrame([{"ticker": "A", "ex_date": "2024-01-05", "type": "dividend",
                             "value": 10.2}])                 # ratio (102-10.2)/102 = 0.9
    end = _DATES[-1]
    total = adjust_bars(raw, actions, end)                    # pre-ex prices * 0.9
    split_only = adjust_bars(raw, actions[actions["type"] == "split"], end)
    j = _long_lead(100.0, 92.0, 120.0)

    # Total-return bars alone gap the entry (90) through the as-traded stop (92).
    assert evaluate(j, {"A": total}).iloc[0]["exit_reason"] == "gap_through_stop"

    r = evaluate(j, {"A": total}, trade_bars_by_ticker={"A": split_only}).iloc[0]
    assert r["exit_reason"] == "horizon" and r["bars_held"] == 5
    assert r["exit_px"] == pytest.approx(95.0)
    assert r["realized_return"] == pytest.approx(-0.05)
    assert r["r_multiple"] == pytest.approx(-0.05 * 100 / 8)
    assert not r["worked"]
    # Horizon returns stay on the total-return series.
    assert r["entry_px"] == pytest.approx(90.0)
    assert r["fwd_1d"] == pytest.approx(100.5 / 100 - 1)
    assert r["fwd_5d"] == pytest.approx(95.0 / 90.0 - 1)
    assert r["fwd_hold"] == pytest.approx(95.0 / 90.0 - 1)


def test_split_after_as_of_trade_matches_the_as_traded_outcome():
    # Economic (as-traded, no split) path; the stock touches the 109 target on day 4.
    traded = _ohlc([(100, 100.1, 99.9, 100), (100, 101, 99.5, 100.5),
                    (100.5, 103, 100, 102), (102, 105, 101, 104),
                    (104, 110, 103, 108), (108, 109, 106, 107)])
    raw = traded.copy()
    post = raw["date"] >= "2024-01-05"                       # 2:1 split ex 01-05
    raw.loc[post, ["open", "high", "low", "close"]] /= 2.0
    actions = pd.DataFrame([{"ticker": "A", "ex_date": "2024-01-05", "type": "split",
                             "value": 2.0}])
    end = _DATES[-1]
    split_only = adjust_bars(raw, actions[actions["type"] == "split"], end)
    j = _long_lead(100.0, 97.0, 109.0, hold=5)
    rebased = rebase_levels(j, actions, end=end)
    assert rebased.loc[0, ["entry", "stop", "target"]].tolist() == [50.0, 48.5, 54.5]

    want = evaluate(j, {"A": traded}).iloc[0]                 # as traded, no split
    got = evaluate(rebased, {"A": adjust_bars(raw, actions, end)},
                   trade_bars_by_ticker={"A": split_only}).iloc[0]
    assert got["exit_reason"] == want["exit_reason"] == "target"
    assert got["bars_held"] == want["bars_held"] == 4
    assert got["realized_return"] == pytest.approx(want["realized_return"])
    assert got["r_multiple"] == pytest.approx(want["r_multiple"])
    assert got["exit_px"] == pytest.approx(want["exit_px"] / 2.0)
