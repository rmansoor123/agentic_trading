import numpy as np
import pandas as pd

from barstore import health as H


def _metrics(n=200, seed=0, **over):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"ticker": [f"T{i}" for i in range(n)],
                       "rsi": rng.uniform(20, 80, n), "ret_1d": rng.normal(0, 0.02, n),
                       "market_cap": rng.uniform(1e9, 1e11, n), "sector": "Tech"})
    for k, v in over.items():
        df[k] = v
    return df


def _history(days=8, **over):
    return pd.concat([H.profile(_metrics(seed=i, **over), "metrics", f"2026-12-{i + 1:02d}")
                      for i in range(days)], ignore_index=True)


def _rules(findings):
    return {(f["column"], f["rule"], f["severity"]) for f in findings}


def test_a_normal_day_is_clean():
    today = H.profile(_metrics(seed=99), "metrics", "2026-12-20")
    assert H.compare(today, _history()) == []


def test_type_change_is_critical_like_the_macd_dict_bug():
    bad = _metrics(seed=99)
    bad["rsi"] = [{"v": 1}] * len(bad)
    f = H.compare(H.profile(bad, "metrics", "2026-12-20"), _history())
    assert ("rsi", "type changed", "critical") in _rules(f)


def test_missing_values_jump_is_critical_like_the_adx_bug():
    bad = _metrics(seed=99)
    bad.loc[: len(bad) // 2, "rsi"] = np.nan
    f = H.compare(H.profile(bad, "metrics", "2026-12-20"), _history())
    assert ("rsi", "missing values jumped", "critical") in _rules(f)


def test_zero_jump_and_absolute_market_cap_rule():
    bad = _metrics(seed=99)
    bad.loc[: len(bad) // 2, "market_cap"] = 0.0
    today = H.profile(bad, "metrics", "2026-12-20")
    assert ("market_cap", "zeros jumped", "critical") in _rules(H.compare(today, _history()))
    assert H.absolute_rules(today, {}, market_cap_zero=0.5)[0]["rule"] == "zero market cap"


def test_absolute_rule_catches_non_numeric_without_history():
    bad = _metrics()
    bad["rsi"] = "x"
    f = H.absolute_rules(H.profile(bad, "metrics", "2026-12-01"), {"metrics": {"rsi"}})
    assert ("rsi", "not numeric", "critical") in _rules(f)


def test_median_shift_scaled_by_spread():
    bad = _metrics(seed=99)
    bad["rsi"] = bad["rsi"] + 200
    f = H.compare(H.profile(bad, "metrics", "2026-12-20"), _history())
    assert ("rsi", "typical value moved", "critical") in _rules(f)


def test_too_little_history_compares_nothing():
    bad = _metrics(seed=99)
    bad["rsi"] = np.nan
    assert H.compare(H.profile(bad, "metrics", "2026-12-20"), _history(days=3)) == []


def test_an_accepted_day_becomes_the_new_normal():
    hist = _history()
    shifted = _metrics(seed=50)
    shifted["rsi"] = shifted["rsi"] + 200
    acc = H.profile(shifted, "metrics", "2026-12-15").assign(accepted=True)
    hist = pd.concat([hist, acc], ignore_index=True)
    again = _metrics(seed=99)
    again["rsi"] = again["rsi"] + 200
    f = H.compare(H.profile(again, "metrics", "2026-12-20"), hist)
    assert not [x for x in f if x["column"] == "rsi"]


def test_status():
    assert H.status([]) == "ok"
    assert H.status([{"severity": "warn"}]) == "warn"
    assert H.status([{"severity": "warn"}, {"severity": "critical"}]) == "critical"
