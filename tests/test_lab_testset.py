import numpy as np
import pandas as pd

from barstore.lab import testset as T
from barstore.lab.fast_bars import factors


def test_a_filing_dated_on_the_last_day_of_the_quarter_is_not_believed():
    got = T.public_day(pd.Series(["2020-03-31"] * 4), pd.Series(["2020-05-06", "2020-03-31", None, "2020-04-02"]))
    assert got.tolist() == ["2020-05-06", "2020-05-30", "2020-05-30", "2020-05-30"]


def test_placeholder_earnings_dates_are_dropped_but_unknown_periods_kept():
    e = pd.DataFrame({"report_date": ["2016-09-30", "2016-10-20", "2016-10-20"], "period_end": ["2016-09-30", "2016-09-30", None]})
    assert T.believable_reports(e).tolist() == [False, True, True]


def bars(t, close, adj, first="2020-01-01"):
    d = pd.bdate_range(first, periods=len(close)).strftime("%Y-%m-%d")
    c = np.asarray(close, float)
    return pd.DataFrame({"ticker": t, "date": d, "open": c, "high": c, "low": c, "close": c, "adjusted_close": np.asarray(adj, float), "volume": 1e6})


def test_actions_read_from_the_adjusted_close_give_the_adjusted_close_back():
    raw = np.r_[np.full(30, 100.0), np.full(30, 50.0), np.full(30, 49.0)]                # 2 for 1, then a dividend of 1 on 50
    f = np.r_[np.full(30, 0.5 * 0.98), np.full(30, 0.98), np.ones(30)]
    d = bars("X~", raw, (raw * f).round(4)); a = T.dead_actions(d)
    assert len(a) == 2 and np.allclose(a["value"], [2, 1 / 0.98], rtol=1e-4)
    got = factors(d["date"].to_numpy(object), raw, list(zip(a["ex_date"], a["type"], a["value"])))
    assert np.allclose(raw * got, d["adjusted_close"], rtol=1e-4)


def test_rounding_is_not_a_dividend():
    raw = np.linspace(10, 12, 300)
    assert T.dead_actions(bars("X~", raw, (raw * 0.013).round(4))).empty


def test_renamed_companies_are_not_counted_twice_and_bad_prices_go():
    p = 20 + np.cumsum(np.random.default_rng(0).normal(0, .3, 80)).round(2)
    d = pd.concat([bars("OLD~", p, p), bars("GONE~", p + 7.77, p + 7.77)]); d.loc[d.index[5], ["open", "high", "low", "close"]] = 1_000_000
    live = bars("NEW", p, p)[["ticker", "date", "close"]]
    kept, twins = T.clean_dead(d, None, live)
    assert twins == ["OLD~"] and set(kept["ticker"]) == {"GONE~"} and len(kept) == 79


def test_holders_of_a_failed_company_lose_more_and_of_a_bought_one_do_not():
    d = pd.concat([bars("FAIL~", [100] * 20 + [30], [100] * 20 + [30]), bars("SOLD~", [100] * 20 + [130], [100] * 20 + [130])])
    s = pd.bdate_range("2020-01-01", periods=40).strftime("%Y-%m-%d").tolist(); g = T.last_payment(d, s)
    assert len(g[g["ticker"] == "SOLD~"]) == 21
    f = g[g["ticker"] == "FAIL~"]; assert len(f) == 22 and f["close"].iloc[-1] == 21 and f["date"].iloc[-1] == s[21]


def test_records_that_mix_two_companies_are_found_and_real_crashes_kept():
    a = np.full(40, 30.0); flip = a.copy(); flip[20:23] = 180
    moved, crash, squeeze = a.copy(), a.copy(), a.copy(); moved[20:] = 200; crash[20:] = 1.5; squeeze[20:] = 66
    d = pd.concat([bars(t, x, x) for t, x in (("CRASH~", crash), ("FLIP~", flip), ("MOVED~", moved), ("SQUEEZE~", squeeze))], ignore_index=True)
    out, start = T.two_companies(d)
    assert out == ["FLIP~"] and start == {"MOVED~": d["date"].iloc[20]}
