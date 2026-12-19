import numpy as np
import pandas as pd
import pytest

from barstore.macro import market, series


# ---- series: parsing, release lags, point-in-time lookup -----------------------------

def test_parse_fred_csv_drops_missing_values():
    text = "observation_date,VIXCLS\n2024-01-02,13.2\n2024-01-03,.\n2024-01-04,14.0\n"
    df = series.parse_fred_csv(text)
    assert df["date"].tolist() == ["2024-01-02", "2024-01-04"]
    assert df["value"].tolist() == [13.2, 14.0]


def test_parse_fred_csv_rejects_a_blocked_page():
    with pytest.raises(ValueError):
        series.parse_fred_csv("<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD></HTML>")


def test_daily_value_is_usable_the_next_business_day():
    av = series.available_dates(pd.Series(["2024-01-05", "2024-01-08"]), "session")
    assert av.tolist() == ["2024-01-08", "2024-01-09"]       # Friday -> Monday


def test_weekly_claims_usable_from_release_thursday():
    # ICSA week ending Saturday 2024-01-06 is released Thursday 2024-01-11
    av = series.available_dates(pd.Series(["2024-01-06"]), series.SERIES["CLAIMS"].lag)
    assert av.tolist() == ["2024-01-11"]
    # NFCI week ending Friday 2024-01-05 is released Wednesday 2024-01-10
    av = series.available_dates(pd.Series(["2024-01-05"]), series.SERIES["NFCI"].lag)
    assert av.tolist() == ["2024-01-10"]


def test_asof_never_uses_a_value_before_it_is_available():
    spec = series.SERIES["VIX"]
    s = series.stamp(spec, pd.DataFrame({"date": ["2024-01-02", "2024-01-03"],
                                         "value": [10.0, 20.0]}), "fred")
    v = series.asof(s, "VIX", ["2024-01-02", "2024-01-03", "2024-01-04"])
    assert np.isnan(v["2024-01-02"])          # the 2nd's close is usable on the 3rd
    assert v["2024-01-03"] == 10.0
    assert v["2024-01-04"] == 20.0


def test_fetch_series_falls_back_to_eodhd_when_fred_is_blocked():
    class Resp:
        def __init__(self, text=None, js=None):
            self.text, self._js = text, js

        def raise_for_status(self):
            pass

        def json(self):
            return self._js

    class Sess:
        def get(self, url, params=None, timeout=None, headers=None):
            if "fred" in url:
                return Resp(text="<HTML>Access Denied</HTML>")
            return Resp(js=[{"date": "2024-01-02", "close": 13.0}])

    df = series.fetch_series(series.SERIES["VIX"], "tok", Sess(), pause=0)
    assert df["source"].tolist() == ["eodhd"] and df["value"].tolist() == [13.0]


def test_store_keeps_a_series_when_its_refetch_fails(tmp_path):
    st = series.SeriesStore(str(tmp_path))
    spec = series.SERIES["VIX"]
    st.replace([series.stamp(spec, pd.DataFrame({"date": ["2024-01-02"], "value": [1.0]}), "fred")])
    st.replace([])
    assert len(st.read()) == 1


# ---- breadth and industries ------------------------------------------------------------

def _bars(tickers, n=260, drift=None, start="2023-01-02"):
    dates = pd.bdate_range(start, periods=n).strftime("%Y-%m-%d")
    rows = []
    for i, t in enumerate(tickers):
        d = (drift or {}).get(t, 0.001)
        close = 20.0 * np.cumprod(np.full(n, 1 + d))
        rows.append(pd.DataFrame({"ticker": t, "date": dates, "open": close, "high": close,
                                  "low": close, "close": close, "volume": 1e6,
                                  "raw_close": close, "split_close": close}))
    return pd.concat(rows, ignore_index=True)


def test_breadth_counts_rising_and_falling_names():
    b = _bars(["UP1", "UP2", "DN1"], drift={"DN1": -0.001})
    out = market.finish_breadth(market.breadth_sums(b))
    last = out.iloc[-1]
    assert last["n"] == 3
    assert last["pct_above_50"] == pytest.approx(2 / 3)
    assert last["new_highs"] == 2 and last["new_lows"] == 1
    assert last["ad_ratio"] == pytest.approx(1 / 3)


def test_breadth_sums_add_across_chunks():
    b = _bars(["A", "B", "C", "D"], drift={"C": -0.002})
    whole = market.finish_breadth(market.breadth_sums(b))
    parts = pd.concat([market.breadth_sums(b[b["ticker"].isin(["A", "C"])]),
                       market.breadth_sums(b[b["ticker"].isin(["B", "D"])])])
    pd.testing.assert_frame_equal(whole, market.finish_breadth(parts))


def test_ineligible_names_are_left_out():
    b = _bars(["OK", "PENNY"])
    b.loc[b["ticker"] == "PENNY", "raw_close"] = 1.0
    out = market.finish_breadth(market.breadth_sums(b))
    assert out["n"].iloc[-1] == 1


def test_industry_equal_and_cap_weight_returns():
    tickers = [f"T{i}" for i in range(6)]
    b = _bars(tickers, n=40, drift={"T0": 0.01})
    groups = pd.DataFrame({"ticker": tickers, "level": "industry", "group": "Widgets"})
    shares = pd.Series({t: (1e6 if t != "T0" else 5e6) for t in tickers})
    out = market.finish_industries(market.industry_sums(b, groups, shares))
    last = out.iloc[-1]
    assert last["n"] == 6
    assert last["ret_ew"] == pytest.approx((0.01 + 5 * 0.001) / 6, rel=1e-6)
    prev = b[b["date"] == sorted(b["date"].unique())[-2]].set_index("ticker")["split_close"]
    cap = prev * shares                             # yesterday's cap weights today's return
    w0 = cap["T0"] / cap.sum()
    assert last["ret_cw"] == pytest.approx(w0 * 0.01 + (1 - w0) * 0.001, rel=1e-6)


def test_industry_needs_min_members():
    tickers = ["A", "B", "C"]
    b = _bars(tickers, n=30)
    groups = pd.DataFrame({"ticker": tickers, "level": "industry", "group": "Tiny"})
    out = market.finish_industries(market.industry_sums(b, groups))
    assert out["ret_ew"].isna().all()


def test_industry_return_uses_previous_day_membership():
    tickers = [f"T{i}" for i in range(5)] + ["NEW"]
    b = _bars(tickers, n=30)
    # NEW becomes eligible only on the last day: its last-day return must not count
    late = (b["ticker"] == "NEW") & (b["date"] < b["date"].max())
    b.loc[late, "raw_close"] = 1.0
    b.loc[(b["ticker"] == "NEW") & (b["date"] == b["date"].max()), "close"] *= 1.5
    groups = pd.DataFrame({"ticker": tickers, "level": "industry", "group": "G"})
    out = market.finish_industries(market.industry_sums(b, groups))
    assert out["n"].iloc[-1] == 5
    assert out["ret_ew"].iloc[-1] == pytest.approx(0.001, rel=1e-6)


def test_curve_is_derived_when_fred_has_none():
    st = pd.concat([
        series.stamp(series.SERIES["UST10Y"], pd.DataFrame({"date": ["2024-01-02", "2024-01-03"], "value": [4.0, 4.1]}), "eodhd"),
        series.stamp(series.SERIES["UST3M"], pd.DataFrame({"date": ["2024-01-03"], "value": [5.0]}), "eodhd"),
    ])
    d = series.derive_curve(st)
    assert d["date"].tolist() == ["2024-01-03"]
    assert d["value"].iloc[0] == pytest.approx(-0.9)
    assert d["available"].iloc[0] == "2024-01-04"


def test_update_all_stops_asking_fred_after_it_blocks(tmp_path):
    calls = []

    class Resp:
        status_code = 403
        text = "<HTML>Access Denied</HTML>"

        def raise_for_status(self):
            pass

    class Sess:
        def get(self, url, params=None, timeout=None, headers=None):
            calls.append(url)
            return Resp()

    rep = series.update_all(str(tmp_path), None, ids=["HY_OAS", "IG_OAS", "NFCI"],
                            session=Sess(), pause=0, progress=lambda m: None)
    assert len(calls) == 1                       # asked once, then skipped
    assert all(v.startswith("FAILED") for v in rep.values())


def test_one_bad_print_cannot_dominate_an_industry():
    tickers = [f"T{i}" for i in range(5)]
    b = _bars(tickers, n=30)
    last = b["date"].max()
    b.loc[(b["ticker"] == "T0") & (b["date"] == last), "close"] *= 40   # +3,900% glitch
    groups = pd.DataFrame({"ticker": tickers, "level": "industry", "group": "G"})
    out = market.finish_industries(market.industry_sums(b, groups))
    assert out["ret_ew"].iloc[-1] <= (1.0 + 4 * 0.001) / 5 + 1e-9
