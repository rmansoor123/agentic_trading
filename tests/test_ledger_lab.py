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
