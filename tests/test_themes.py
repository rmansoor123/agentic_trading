import numpy as np
import pandas as pd
import pytest

from barstore import themes as T

DAYS = pd.bdate_range("2014-01-01", "2020-06-30").strftime("%Y-%m-%d")


def _line(**grow):
    n = np.arange(len(DAYS)) / 252
    return pd.DataFrame({k: 100 * (1 + g) ** n for k, g in grow.items()}, index=DAYS)


def test_the_list_is_clean():
    names, funds = [t.name for t in T.THEMES], [t.fund for t in T.THEMES if t.fund]
    assert len(set(names)) == len(names) and len(set(funds)) == len(funds) and all(t.fund or t.industry for t in T.THEMES) and all(t.stocks for t in T.THEMES)


def test_years_and_what_came_after():
    c = _line(A=0.5, S=0.1)
    c.loc[c.index >= "2017-01-01", "A"] = c["A"][c.index < "2017-01-01"].iloc[-1] * 0.5
    y = T.yearly(c[["A"]])
    assert y.loc["2015", "A"] == pytest.approx(0.51, abs=0.03) and np.isnan(y.loc["2014", "A"])
    a = T.after(c[["A"]], "A", 2016, c["S"])
    assert a["next"][1] == pytest.approx(-0.5) and a["spy"][1] == pytest.approx(0.1, abs=0.01) and a["fall"] == pytest.approx(-0.5) and a["unfinished"] == []
    b = T.after(c[["A"]], "A", 2018, c["S"])
    assert b["next"][3] is None and b["unfinished"] == [2]


def test_readings_use_only_the_past():
    c = _line(A=0.2, B=-0.1) * (1 + np.random.default_rng(0).normal(0, 0.01, (len(DAYS), 2)))
    m = c * 1e6
    full, cut = T.readings(c, m), T.readings(c.iloc[:1000], m.iloc[:1000])
    assert set(full) == set(T.READINGS)
    for k in full:
        pd.testing.assert_frame_equal(full[k].iloc[:1000], cut[k])


def test_a_lasting_trend_is_found_and_noise_is_not():
    rng = np.random.default_rng(1)
    days = pd.bdate_range("2005-01-03", "2024-12-31").strftime("%Y-%m-%d")
    drift = np.linspace(-0.001, 0.001, 30)
    c = pd.DataFrame(100 * np.exp(np.cumsum(drift + rng.normal(0, 0.005, (len(days), 30)), axis=0)), index=days, columns=[f"F{i}" for i in range(30)])
    spy = pd.Series(100 * np.exp(np.arange(len(days)) * 0.0001), index=days)
    got = {(r["reading"], r["months"], r["end"]): r for r in T.tests(c, c * 1e6, spy)}
    assert got["r12_1", 12, "top"]["passed"] and got["r12_1", 12, "bottom"]["passed"] and abs(got["vol", 12, "top"]["t"]) < 3
    assert len(got) == 40


def test_a_fund_opened_at_the_peak():
    c = _line(S=0.1, A=-0.3)
    r = T.launches(pd.concat([c[["A"]], c[["A"]].rename(columns={"A": "B"}) * 1.0], axis=1), {"A": DAYS[0], "B": DAYS[10]}, c["S"])
    assert r[0]["vs_spy"] == pytest.approx(-0.4, abs=0.01) and r[0]["behind"] == 1
