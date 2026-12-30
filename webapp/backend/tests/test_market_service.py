import math
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from demo_data import generate_demo_store     # noqa: E402
from market_service import MarketService, _etf_summary       # noqa: E402
from service import BadRequest                  # noqa: E402

# demo tickers stand in for ETFs — the demo store has no ETF bars
CFG = {
    "history_months": 6,
    "holdings_aliases": {"OLDX": "XOM"},
    "sector_etfs": {"Technology": "AAPL", "Energy": "XOM"},
    "groups": [
        {"name": "Benchmarks", "etfs": {"MSFT": "Stand-in index"}},
        {"name": "Sectors", "etfs": {"AAPL": "Tech stand-in", "XOM": "Energy stand-in",
                                     "NOPE": "Not in store"}},
    ],
}

HOLDINGS = pd.DataFrame({
    "ticker": ["AAPL", "NVDA", "OLDX", "JPM", "GONE"],
    "name": ["Apple", "NVIDIA", "Exxon", "JPMorgan", "Delisted Co"],
    "sector": ["Technology", "Technology", "Energy", "Financial Services", "Energy"],
    "industry": [""] * 5,
    "weight": [0.40, 0.30, 0.15, 0.10, 0.05],
})


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    s = MarketService(str(tmp_path), config=CFG)
    s.save_holdings(HOLDINGS, s._session_dates()[-1])
    return s


def test_precompute_reports_coverage_of_priceable_holdings(svc):
    out = svc.precompute()
    assert out["holdings"] == 4                     # GONE has no bars; OLDX aliased to XOM
    assert out["coverage"] == pytest.approx(0.95)
    assert out["etfs"] == 3                         # NOPE is not in the store


def test_estimated_return_equals_sum_of_sector_contributions(svc):
    svc.precompute()
    d = svc.day()
    assert d["date"] == d["dates"][-1]
    assert sum(s["contrib"] for s in d["sectors"]) == pytest.approx(d["est_ret"])
    assert {s["sector"] for s in d["sectors"]} == {"Technology", "Energy", "Financial Services"}
    tech = next(s for s in d["sectors"] if s["sector"] == "Technology")
    assert tech["etf"] == "AAPL" and tech["etf_ret"] is not None
    assert d["residual"] == pytest.approx(d["spy_ret"] - d["est_ret"])


def test_day_movers_are_ranked_and_named(svc):
    svc.precompute()
    d = svc.day()
    lead = [m["contrib"] for m in d["leaders"]]
    lag = [m["contrib"] for m in d["laggards"]]
    assert lead == sorted(lead, reverse=True)
    assert lag == sorted(lag)
    names = {m["ticker"]: m["name"] for m in d["leaders"] + d["laggards"]}
    assert names["XOM"] == "Exxon"                  # name follows the alias


def test_day_groups_list_every_configured_etf(svc):
    svc.precompute()
    groups = svc.day()["groups"]
    assert [g["name"] for g in groups] == ["Benchmarks", "Sectors"]
    sect = {e["ticker"]: e["ret"] for e in groups[1]["etfs"]}
    assert sect["NOPE"] is None and sect["AAPL"] is not None


def test_day_rejects_unknown_date(svc):
    svc.precompute()
    with pytest.raises(BadRequest):
        svc.day("1999-01-01")


def test_trend_cumulates_contributions_and_splits_by_month(svc):
    svc.precompute()
    t = svc.trend(months=3)
    last = t["series"][-1]
    assert sum(last[s] for s in t["sectors"]) == pytest.approx(sum(t["totals"].values()))
    for m in t["monthly"]:
        assert sum(m["sectors"].values()) + m["other"] == pytest.approx(m["spy_ret"])
    assert t["start"] > (pd.Timestamp(t["end"]) - pd.DateOffset(months=3)).strftime("%Y-%m-%d")


def test_trend_window_bounds(svc):
    svc.precompute()
    with pytest.raises(BadRequest):
        svc.trend(months=0)


def test_etfs_show_single_days_for_short_periods_and_a_summary_for_all(svc, monkeypatch):
    svc.precompute()
    h = svc.etfs("5D")
    assert h["daily"] and len(h["dates"]) == 5 and [r["ticker"] for r in h["rows"]] == ["MSFT", "AAPL", "XOM", "NOPE"]
    assert h["rows"][3]["rets"] == [None] * 5 and h["rows"][3]["summary"] is None
    r = h["rows"][0]
    assert r["summary"]["ret"] == pytest.approx(math.prod(1 + x for x in r["rets"]) - 1) and r["summary"]["month"] is None
    monkeypatch.setattr("market_service.DAILY_MAX", 4)
    long = svc.etfs("5D")
    assert not long["daily"] and long["dates"] == [] and long["rows"][0]["rets"] == [] and long["rows"][0]["summary"] == r["summary"]
    assert svc.etfs(start=h["dates"][1], end=h["dates"][3])["days"] == 3
    for bad in ({"period": "9Y"}, {"start": "1999-01-01", "end": "1999-01-02"}):
        with pytest.raises(BadRequest):
            svc.etfs(**bad)


def test_areas_add_funds_to_the_returns_table_only(tmp_path):
    generate_demo_store(str(tmp_path), seed=3)
    s = MarketService(str(tmp_path), config={**CFG, "areas": [{"name": "Chips", "etfs": {"NVDA": "Chips", "XOM": "Energy"}}]})
    s.precompute()
    assert [(r["ticker"], r["group"]) for r in s.etfs("5D")["rows"]] == [("NVDA", "Chips"), ("XOM", "Chips")] and s.etfs("5D")["rows"][0]["summary"]
    assert [e["ticker"] for g in s.day()["groups"] for e in g["etfs"]] == ["MSFT", "AAPL", "XOM", "NOPE"]      # the index page keeps its short list


def test_the_real_config_lists_each_fund_once():
    from barstore.config import load_config
    areas = load_config(os.path.join(os.path.dirname(__file__), "..", "..", "..", "config.yaml")).market_map["areas"]
    names = [t for g in areas for t in g["etfs"]]
    assert len(names) == len(set(names)) and {"SPY", "BUG", "XBI"} <= set(names)


def test_compare_columns_are_the_same_in_every_period(svc):
    svc.precompute()
    a, b = svc.etfs("5D")["rows"], svc.etfs("10D")["rows"]
    assert [r["compare"] for r in a] == [r["compare"] for r in b] and list(a[0]["compare"]) == ["6M", "YTD", "1Y", "3Y", "5Y", "10Y"]
    assert all(v is None for v in a[3]["compare"].values())                              # NOPE is not stored


def test_compare_starts_each_period_on_the_right_close():
    from barstore import market_map as mm
    days = pd.bdate_range("2015-01-01", "2026-12-29").strftime("%Y-%m-%d")
    x = pd.DataFrame({"old": np.arange(1.0, len(days) + 1), "new": np.arange(1.0, len(days) + 1)}, index=days)
    x.loc[:"2024-01-01", "new"] = np.nan
    old, new = mm.compare(x).set_index("ticker").loc[["old", "new"]].to_dict("records")
    end = float(len(days))
    for k, base in {"6M": end - 126, "1Y": end - 252, "YTD": x["old"][:"2025-12-31"].iloc[-1], "3Y": x.at["2023-12-29", "old"], "5Y": x.at["2021-12-29", "old"], "10Y": x.at["2016-12-29", "old"]}.items():
        assert old[k] == pytest.approx(end / base - 1), k
    assert new["1Y"] == old["1Y"] and np.isnan(new["3Y"]) and np.isnan(new["10Y"])


def test_etf_summary_reads_the_path():
    x = _etf_summary(pd.Series([0.10, -0.20, 0.0, 0.05]))
    assert x["ret"] == pytest.approx(1.1 * 0.8 * 1.05 - 1) and (x["up"], x["down"]) == (2, 1)
    assert x["fall"] == pytest.approx(-0.20) and x["from_high"] == pytest.approx(0.8 * 1.05 - 1) and x["line"][0] == 1.0
    assert _etf_summary(pd.Series([None, 0.1])) is None


def test_precompute_without_holdings_still_serves_etf_returns(tmp_path):
    generate_demo_store(str(tmp_path), seed=3)
    s = MarketService(str(tmp_path), config=CFG)
    assert s.precompute()["holdings"] == 0
    d = s.day()
    assert d["sectors"] == [] and d["leaders"] == [] and d["spy_ret"] is not None
    assert len(s.etfs("5D")["rows"]) == 4


def test_views_before_precompute_raise_bad_request(tmp_path):
    generate_demo_store(str(tmp_path), seed=3)
    with pytest.raises(BadRequest):
        MarketService(str(tmp_path), config=CFG).day()


def test_save_holdings_replaces_same_day_snapshot(svc):
    d = svc._session_dates()[-1]
    assert svc.save_holdings(HOLDINGS.head(2), d) == 2
    h = pd.read_parquet(svc._path("spy_holdings"))
    assert len(h) == 2


def test_window_parts_add_up_to_the_compounded_return(svc):
    svc.precompute()
    w = svc.window("3M")
    assert w["days"] == 63 and w["date"] == w["dates"][-1] and w["start"] == w["dates"][-63]
    index = svc._table("index").set_index("date").loc[w["start"]:w["date"]]
    assert w["spy_ret"] == pytest.approx((1 + index["spy_ret"]).prod() - 1)
    assert sum(s["contrib"] for s in w["sectors"]) == pytest.approx(w["est_ret"])
    assert w["residual"] == pytest.approx(w["spy_ret"] - w["est_ret"])
    stocks = {m["ticker"]: m["contrib"] for m in w["leaders"] + w["laggards"]}
    assert sum(stocks.values()) == pytest.approx(w["est_ret"])
    assert all(m["contrib"] > 0 for m in w["leaders"]) and all(m["contrib"] < 0 for m in w["laggards"])


def test_another_index_fund_gets_its_own_tables(svc):
    svc.cfg = {**CFG, "indexes": {"SPY": "S&P 500", "MSFT": "Stand-in index", "XOM": "No holdings yet"}}
    svc.save_holdings(HOLDINGS[HOLDINGS["ticker"].isin(["AAPL", "NVDA"])], svc._session_dates()[-1], "MSFT")
    out = svc.precompute()
    assert out["funds"]["MSFT"]["holdings"] == 2 and "XOM" not in out["funds"]
    w, spy = svc.window("1M", fund="MSFT"), svc.window("1M")
    assert w["index"] == "Stand-in index" and [f["fund"] for f in w["funds"]] == ["SPY", "MSFT"]
    assert w["spy_ret"] == pytest.approx(next(e["ret"] for g in w["groups"] for e in g["etfs"] if e["ticker"] == "MSFT"))
    assert {m["ticker"] for m in w["best"] + w["worst"]} == {"AAPL", "NVDA"} != {m["ticker"] for m in spy["best"] + spy["worst"]}
    assert svc.trend(3, "MSFT")["spy_total"] != svc.trend(3)["spy_total"]
    with pytest.raises(BadRequest):
        svc.window("1M", fund="NOPE")


def test_window_of_one_day_matches_the_day_view(svc):
    svc.precompute()
    d, w = svc.day(), svc.window("1D")
    assert w["days"] == 1 and w["spy_ret"] == pytest.approx(d["spy_ret"])
    assert {s["sector"]: s["contrib"] for s in w["sectors"]} == pytest.approx({s["sector"]: s["contrib"] for s in d["sectors"]})


def test_window_takes_any_two_dates_and_only_offers_covered_periods(svc):
    svc.precompute()
    dates = svc.dates()
    w = svc.window(start=dates[3], end=dates[9])
    assert (w["start"], w["date"], w["days"]) == (dates[3], dates[9], 7)
    assert "1Y" not in w["periods"]                 # six months stored
    with pytest.raises(BadRequest):
        svc.window("1Y")
    with pytest.raises(BadRequest):
        svc.window(start="1990-01-01", end="1990-02-01")


def test_window_ranks_performers_by_return_and_skips_part_period_stocks(svc):
    svc.precompute()
    w = svc.window("1M")
    best, worst = [m["ret"] for m in w["best"]], [m["ret"] for m in w["worst"]]
    assert best == sorted(best, reverse=True) and worst == sorted(worst) and best[0] == max(best + worst)
    stocks = svc._table("stocks")
    late = w["best"][0]["ticker"]                   # pretend the winner only listed on the second day
    svc._write("stocks", stocks[~((stocks["ticker"] == late) & (stocks["date"] == w["start"]))])
    assert late not in {m["ticker"] for m in svc.window("1M")["best"]}


def test_a_fund_price_that_is_wrong_for_one_day_is_skipped():
    from barstore import market_map as mm
    x = mm.drop_bad_prints(pd.DataFrame({"bad": [60.0, 20.0, 61.0, 62.0], "fell": [60.0, 20.0, 21.0, 20.0], "calm": [60.0, 66.0, 60.0, 61.0]}))
    assert x["bad"].tolist() == [60.0, 60.0, 61.0, 62.0] and x["fell"].tolist() == [60.0, 20.0, 21.0, 20.0] and x["calm"].tolist() == [60.0, 66.0, 60.0, 61.0]
