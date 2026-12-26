import json

import numpy as np
import pandas as pd
import pytest
from barstore.macro import correlation as X, etfs, relative as V

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2023-01-02", periods=900)]


def test_every_industry_has_one_fund():
    inds = [i for _, _, x in etfs.ETFS.values() for i in x]
    assert len(inds) == len(set(inds)) == len(etfs.BY_INDUSTRY)


def test_the_stretch_is_the_spread_with_todays_beta():
    rng = np.random.default_rng(1)
    x = pd.Series(rng.normal(0, 0.01, 400))
    a, b = (100 * (1 + s).cumprod() for s in (1.5 * x + rng.normal(0, 0.003, 400), x))
    z, cor = V.stretch(a, b)
    ra, rb = a.pct_change().tail(252), b.pct_change().tail(252)
    beta = np.cov(ra, rb)[0, 1] / rb.var()
    s = (np.log(a) - beta * np.log(b)).tail(60)
    assert z.iloc[-1] == pytest.approx((s.iloc[-1] - s.mean()) / s.std()) and cor.iloc[-1] == pytest.approx(ra.corr(rb))


def test_a_cheap_stock_scores_below_zero():
    rng = np.random.default_rng(2)
    f = pd.DataFrame({"A": rng.normal(0, 0.01, 80), "B": rng.normal(0, 0.01, 80)})
    gap = np.zeros(80)
    for i in range(1, 80):
        gap[i] = 0.7 * gap[i - 1] + rng.normal(0, 0.004)
    gap[-1] -= 0.04
    r = pd.DataFrame({"A": f["A"] + np.diff(gap, prepend=0), "B": f["B"] - np.diff(gap, prepend=0)})
    s = V.s_scores(r, f)
    assert s["A"].iloc[-1] < -V.ENTER_S and s["B"].iloc[-1] > V.ENTER_S and s.iloc[:59].isna().all().all()
    r.iloc[-5, 0] = np.nan
    assert np.isnan(V.s_scores(r, f)["A"].iloc[-1])


def _closes():
    rng = np.random.default_rng(5)
    m = rng.normal(0, 0.01, 900)
    r = pd.DataFrame({t: m + rng.normal(0, 0.004, 900) for t in [*X.INDEXES, *etfs.ETFS]}, index=DAYS)
    r["GDX"] = np.where(np.arange(900) < 879, m, rng.normal(0, 0.01, 900))      # left the market a month ago
    return 100 * (1 + r).cumprod()


def test_pairs_name_the_cheap_side_as_the_buy():
    c = _closes()
    c.loc[DAYS[-3]:, "KRE"] *= 0.93
    out = V.stretched(c[list(etfs.ETFS)], pd.Series(1e9, index=list(etfs.ETFS)))
    assert out and out[0]["buy"] == "KRE" and out[0]["line"][-1] <= -V.OPEN_Z
    assert sum(p["buy"] == "KRE" for p in out) <= V.EACH
    assert V.stretched(c[list(etfs.ETFS)], pd.Series(1e6, index=list(etfs.ETFS))) == []


def test_the_order_of_the_columns_does_not_change_the_pairs():
    c, m = _closes()[list(etfs.ETFS)], pd.Series(1e9, index=list(etfs.ETFS))
    c.loc[DAYS[-3]:, "KRE"] *= 0.93
    assert V.stretched(c, m) == V.stretched(c[c.columns[::-1]], m)


def test_the_timeline_uses_minutes_for_days_and_days_for_months():
    c, rng = _closes(), np.random.default_rng(7)
    t = pd.DatetimeIndex([pd.Timestamp(f"{d} 14:30", tz="UTC") + pd.Timedelta(minutes=5 * i) for d in ("2026-06-10", "2026-06-11") for i in range(78)])
    m = pd.Series(rng.normal(0, 0.001, len(t)), index=t)
    q = X.quarter_hours({"SPY": 100 * (1 + m).cumprod(), "XLK": 100 * (1 + 2 * m).cumprod(), "KRE": 100 * (1 - m).cumprod()})
    ind = c[["XLK"]].set_axis(["Computer Hardware"], axis=1)
    out = {x["ticker"]: x for x in X.timeline(c, q, ind)}
    json.dumps(list(out.values()), allow_nan=False)
    assert out["XLK"]["corr"]["SPY"]["1D"] > 0.99 and out["KRE"]["corr"]["SPY"]["1D"] < -0.99
    assert out["XLK"]["corr"]["SPY"]["5D"] is None and out["SMH"]["corr"]["SPY"]["1D"] is None      # two days only; no minutes
    r = c.pct_change()
    assert out["XLK"]["corr"]["QQQ"]["3M"] == pytest.approx(r["XLK"].tail(63).corr(r["QQQ"].tail(63)), abs=0.006)
    assert out["GDX"]["state"] == "away" and out["XLK"]["state"] == "steady" and out["XLK"]["industries"] == [{"name": "Computer Hardware", "fit": 1.0, "weak": False}]
    assert len(next(iter(out.values()))["dates"]) == len(out["XLK"]["line"]["SPY"])


def test_index_funds_are_shown_but_never_paired():
    assert set(etfs.INDEX_FUNDS) == {"MDY", "IWM", "QQQ", "QQQM", "QQQI", "SPMO"} and not set(etfs.INDEX_FUNDS) & set(etfs.ETFS)
    c = _closes()
    c = c.assign(**{t: c["SPY"] * (1 + 0.001 * i) for i, t in enumerate(etfs.INDEX_FUNDS)})
    rows = X.timeline(c, pd.DataFrame(), c[[]])
    assert [r["ticker"] for r in rows][:6] == list(etfs.INDEX_FUNDS) and len(rows) == len(etfs.ALL)
