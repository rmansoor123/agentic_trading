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
    d = pd.concat([bars("FAIL~", [100] * 20 + [30], [100] * 20 + [30]), bars("WEAK~", [100] * 10 + [30] * 11, [100] * 10 + [30] * 11), bars("PENNY~", [9] * 10 + [2] * 11, [9] * 10 + [2] * 11), bars("SOLD~", [100] * 20 + [130], [100] * 20 + [130])])
    s = pd.bdate_range("2020-01-01", periods=40).strftime("%Y-%m-%d").tolist(); g = T.last_payment(d, s)
    assert len(g[g["ticker"] == "SOLD~"]) == len(g[g["ticker"] == "WEAK~"]) == 21 and len(g[g["ticker"] == "PENNY~"]) == 22
    f = g[g["ticker"] == "FAIL~"]; assert len(f) == 22 and f["close"].iloc[-1] == 21 and f["date"].iloc[-1] == s[21]


def test_records_that_mix_two_companies_are_found_and_real_crashes_kept():
    a = np.full(40, 30.0); flip = a.copy(); flip[20:23] = 180
    moved, crash, squeeze = a.copy(), a.copy(), a.copy(); moved[20:] = 200; crash[20:] = 1.5; squeeze[20:] = 66
    d = pd.concat([bars(t, x, x) for t, x in (("CRASH~", crash), ("FLIP~", flip), ("MOVED~", moved), ("SQUEEZE~", squeeze))], ignore_index=True)
    out, start = T.two_companies(d)
    assert out == ["FLIP~"] and start == {"MOVED~": d["date"].iloc[20]}


def test_estimated_dates_are_late_enough_and_never_before_the_earnings_report():
    q = pd.Series(["2019-12-31", "2020-03-31", "2020-03-31"]); f = pd.Series([None, "2020-05-01", "2020-05-01"])
    assert T.public_day(q, f).tolist() == ["2020-03-30", "2020-05-01", "2020-05-01"] and T.estimated(q, f).tolist() == [True, False, False]
    assert T.public_day(q, f, pd.Series([None, "2020-05-07", "2021-05-07"])).tolist() == ["2020-03-30", "2020-05-07", "2020-05-01"]


def calm(t, tail, vol, n=60):
    p = 40 * np.cumprod(1 + np.random.default_rng(5).normal(0, .01, n)); p = np.r_[p, p[-1] * np.asarray(tail, float)]
    return bars(t, p, p).assign(volume=np.r_[np.full(n, 1e6), np.asarray(vol, float) * 1e6])


def test_false_crashes_are_repaired_and_real_ones_kept():
    d = pd.concat([calm("CRASH~", [.9, .4, .4], [2, 20, 9]), calm("SPLIT~", [.5, .51, .5], [2, 2, 2]), calm("GONE~", [.02, .02, .02], [.001] * 3), *(calm(f"M{i}~", [1, 1, 1], [1, 1, 1]) for i in range(5))])
    got, log = T.false_crashes(d); last = lambda t: got[got.ticker == t]["adjusted_close"]
    assert dict(zip(log.ticker, log.did)) == {"SPLIT~": "neutral", "GONE~": "ended"}
    assert last("CRASH~").pct_change().min() < -.5 and last("SPLIT~").pct_change().min() > -.05 and len(last("GONE~")) == 60
    a = T.dead_actions(got); assert a.ticker.tolist() == ["SPLIT~"] and abs(a.value.iloc[0] - 2) < .01      # stored as the split it was
    s = pd.bdate_range("2020-01-01", periods=90).strftime("%Y-%m-%d").tolist()
    assert T.last_payment(got, s).groupby("ticker").size().to_dict() == {"CRASH~": 64, "SPLIT~": 63, "GONE~": 60, **{f"M{i}~": 63 for i in range(5)}}      # only the crash lost its holders more


def test_splits_with_a_wrong_day_are_set_right():
    flat = lambda *x: np.r_[[100.0] * 20, x]
    P = {"EARLY": flat(*[25.0] * 20), "NEVER": flat(*[100.0] * 20), "FUND": flat(*[6.25] * 20), "CRASHED": flat(*[6.25] * 20), "FINE": flat(*[25.0] * 20)}
    b = pd.concat([bars(t, p, p) for t, p in P.items()], ignore_index=True); d = b.date.iloc[:40].tolist()
    a = pd.DataFrame([(t, d[23 if t == "EARLY" else 20], "split", 4.0) for t in P] + [("FINE", d[5], "dividend", .5)], columns=["ticker", "ex_date", "type", "value"])
    got, log = T.repair_splits(a, b, {"FUND"})
    assert dict(zip(log.ticker, log.did)) == {"EARLY": "moved", "NEVER": "dropped", "FUND": "twice", "CRASHED": "left"}
    assert got[got.ticker == "EARLY"].ex_date.tolist() == [d[20]] and len(got[got.ticker == "FUND"]) == 2 and "NEVER" not in set(got.ticker) and len(got[got.ticker == "FINE"]) == 2
    for t in ("EARLY", "NEVER", "FUND", "FINE"):
        x = got[(got.ticker == t) & got.type.eq("split")]; f = factors(np.array(d, object), P[t], list(zip(x.ex_date, x.type, x.value))); assert np.allclose(P[t] * f, (P[t] * f)[-1])


def test_a_day_the_whole_market_falls_needs_no_repair():
    got, log = T.false_crashes(pd.concat([calm("OIL~", [.6, .6], [1.2, 1]), *(calm(f"M{i}~", [.92, .92], [1, 1]) for i in range(5))])); assert log.empty


def test_short_interest_goes_to_the_company_that_had_the_symbol_then():
    x = pd.DataFrame({"ticker": ["AB", "AB", "AB", "CD"], "available_from": ["2018-05-01", "2020-05-01", "2023-05-01", "2018-05-01"], "v": range(4)})
    dead = pd.DataFrame({"ticker": ["AB_old~"], "first_date": ["2010-01-01"], "last_date": ["2020-12-31"]}); live = pd.DataFrame({"ticker": ["AB", "CD"], "first_date": ["2022-01-01", "2000-01-01"]})
    assert T.lend(x, dead, live).ticker.tolist() == ["AB_old~", "AB_old~", "AB", "CD"]
