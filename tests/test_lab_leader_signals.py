import numpy as np
import pandas as pd
import pytest

from barstore.lab import leader_signals as ls
from barstore.lab.panel import build_lab_panel

N = 400


def _dates(n=N, start="2020-01-01"):
    return pd.bdate_range(start, periods=n).strftime("%Y-%m-%d")


def _bench(rets=None, n=N):
    r = np.full(n, 0.0005) if rets is None else rets
    close = 100 * np.cumprod(1 + r)
    d = _dates(n)
    return pd.DataFrame({"date": d, "open": close, "high": close, "low": close,
                         "close": close, "volume": 1e9})


def _stock(t, rets, dates=None, price=20.0):
    d = _dates(len(rets)) if dates is None else dates
    close = price * np.cumprod(1 + np.asarray(rets))
    return pd.DataFrame({"ticker": t, "date": d, "open": close, "high": close * 1.01,
                         "low": close * 0.99, "close": close, "volume": 1e6,
                         "raw_close": close, "split_close": close})


def test_momentum_skips_the_last_month():
    rng = np.random.default_rng(0)
    df = _stock("A", rng.normal(0.001, 0.01, N))
    out = ls.add_leader_signals(df, _bench())
    c = df["close"].to_numpy()
    i = N - 1
    assert out["mom_12_1"].iloc[i] == pytest.approx(c[i - 21] / c[i - 252] - 1, rel=1e-9)
    assert out["mom_6_1"].iloc[i] == pytest.approx(c[i - 21] / c[i - 126] - 1, rel=1e-9)


def test_no_lookahead():
    rng = np.random.default_rng(1)
    r = rng.normal(0.001, 0.02, N)
    a = ls.add_leader_signals(_stock("A", r), _bench())
    r2 = r.copy()
    r2[300:] = 0.05                                       # change only the future
    b = ls.add_leader_signals(_stock("A", r2), _bench())
    cols = [c for c in ls.LEADER_COLUMNS if c != "new_listing_ret"]
    pd.testing.assert_frame_equal(a.loc[:299, cols], b.loc[:299, cols])


def test_rs_vs_spy_is_return_minus_spys():
    rng = np.random.default_rng(2)
    df = _stock("A", rng.normal(0.001, 0.01, N))
    bench = _bench(rng.normal(0.0005, 0.01, N))
    out = ls.add_leader_signals(df, bench)
    c, s = df["close"].to_numpy(), bench["close"].to_numpy()
    i = N - 1
    assert out["rs_spy_63"].iloc[i] == pytest.approx(
        (c[i] / c[i - 63] - 1) - (s[i] / s[i - 63] - 1), rel=1e-9)


def test_leader_in_drawdown_only_when_spy_is_down_5pct():
    spy = np.full(N, 0.001)
    spy[350:] = -0.004                                    # ~-18% over the last 50 sessions
    out = ls.add_leader_signals(_stock("A", np.full(N, 0.001)), _bench(spy))
    assert out["leader_dd"].iloc[300] != out["leader_dd"].iloc[300]   # NaN: SPY near its high
    assert out["leader_dd"].iloc[-1] == pytest.approx(1.0)            # stock at its high


def test_down_day_resilience_rewards_names_that_rise_when_spy_falls():
    rng = np.random.default_rng(3)
    m = rng.normal(0, 0.01, N)
    strong = np.where(m < 0, 0.005, m)                    # up on every SPY down day
    weak = m.copy()
    out = ls.add_leader_signals(pd.concat([_stock("S", strong), _stock("W", weak)]), _bench(m))
    last = out.groupby("ticker").last()
    assert last.loc["S", "resil_60"] > 0.003
    assert abs(last.loc["W", "resil_60"]) < 1e-9
    assert last.loc["S", "resil_20"] > 0


def test_rs_vs_industry_uses_the_industry_index():
    df = _stock("A", np.full(N, 0.002))
    d = _dates()
    ctx = ls.LeaderContext(industry_of=pd.Series({"A": "Widgets"}),
                           industry_ret63=pd.DataFrame({"date": d, "group": "Widgets",
                                                        "ind_ret63": 0.05}))
    out = ls.add_leader_signals(df, _bench(), ctx)
    assert out["rs_ind_63"].iloc[-1] == pytest.approx(1.002 ** 63 - 1 - 0.05, rel=1e-9)


def test_new_listing_momentum_for_young_names_only():
    d = _dates()
    young = _stock("NEW", np.full(60, 0.01), dates=d[-60:])
    first = pd.Series({"NEW": d[-60]})
    y = ls.young_rows(young, _bench(), ls.LeaderContext(first_date=first), horizons=(1, 5))
    v = y["new_listing_ret"]
    assert v.iloc[:21].isna().all()                       # younger than 21 sessions
    assert v.iloc[-1] == pytest.approx(1.01 ** 59 - 1, rel=1e-9)
    # a listing whose first stored date is before the loaded window is not "new"
    y2 = ls.young_rows(young, _bench(), ls.LeaderContext(first_date=pd.Series({"NEW": "2010-01-04"})),
                       horizons=(1,))
    assert y2["new_listing_ret"].isna().all()


def _panel_bars():
    rng = np.random.default_rng(5)
    old = [_stock(f"T{i}", rng.normal(0.0005, 0.02, N)) for i in range(25)]
    d = _dates()
    new = [_stock(f"N{i}", rng.normal(0.002, 0.03, 80), dates=d[-80:]) for i in range(3)]
    first = pd.Series({**{f"T{i}": d[0] for i in range(25)}, **{f"N{i}": d[-80] for i in range(3)}})
    return pd.concat(old + new, ignore_index=True), first


def test_young_rows_reach_the_panel_without_moving_other_signals():
    bars, first = _panel_bars()
    bench = _bench()
    ctx = ls.LeaderContext(first_date=first)
    without = build_lab_panel(bars, bench, ["ret_1d"], horizons=(1, 5), leaders=ctx)
    with_new = build_lab_panel(bars, bench, ["ret_1d", "new_listing_ret"], horizons=(1, 5),
                               leaders=ctx)
    assert set(with_new["ticker"]) - set(without["ticker"]) == {"N0", "N1", "N2"}
    a = without.set_index(["ticker", "date"])
    b = with_new.set_index(["ticker", "date"]).loc[a.index]
    for c in ("ret_1d", "w_fwd_1", "w_fwd_5"):
        pd.testing.assert_series_equal(a[c], b[c])
    assert with_new.loc[with_new["ticker"] == "N0", "ret_1d"].isna().all()
    assert with_new.loc[with_new["ticker"] == "N0", "new_listing_ret"].notna().any()
