import datetime as dt
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_fundamentals as F
import precompute_screens as J
from barstore import screens as S, statements

DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end="2026-12-24", periods=280)]


def reply(eps=5.0, currency="USD"):
    ends = [d.strftime("%Y-%m-%d") for d in pd.date_range(end="2026-09-30", periods=8, freq="QE")]
    part = lambda **v: {"currency_symbol": currency, "quarterly": {e: {"date": e, "filing_date": e[:8] + "28", "currency_symbol": currency, **v} for e in ends}}
    return {"General": {"Name": "Aa", "CountryISO": "US"}, "Highlights": {"EarningsShare": eps, "EPSEstimateCurrentYear": 5, "EPSEstimateNextYear": 6, "BookValue": 50, "ReturnOnEquityTTM": "0.2", "RevenuePerShareTTM": 80, "WallStreetTargetPrice": 80, "QuarterlyRevenueGrowthYOY": 0.1},
            "Valuation": {"EnterpriseValue": 70e9}, "SharesStats": {"SharesOutstanding": 1e9}, "SplitsDividends": {"ForwardAnnualDividendRate": 2, "PayoutRatio": 0.4},
            "Financials": {"Income_Statement": part(totalRevenue="20e9", ebitda=3e9, netIncome=1e9), "Cash_Flow": part(freeCashFlow=1e9, totalCashFromOperatingActivities=2e9, dividendsPaid=-5e8), "Balance_Sheet": part(netDebt=10e9)}}


def test_a_reply_becomes_facts_and_quarters_with_filing_dates():
    f, q = statements.facts("A", reply(), "2026-12-26"), statements.quarters("A", reply())
    assert f["roe"] == 0.2 and f["currency"] == "USD" and f["rating"] is None and len(q) == 8
    assert q[-1]["filed"] == "2026-09-28" and q[-1]["revenue"] == 20e9 and q[-1]["debt"] is None
    assert statements.quarters("A", {"General": {}}) == []


def test_dividend_history_ignores_specials_and_counts_only_finished_years():
    rows = [("G", f"{y}-{m}-01", 0.1 * (y - 2010)) for y in range(2012, 2027) for m in ("03", "06", "09", "12")]
    rows += [("G", "2020-12-20", 15.0), ("G", "2027-03-01", 9.0)]
    rows += [("C", f"{y}-{m}-01", 0.5 if y != 2024 else 0.2) for y in range(2012, 2027) for m in ("03", "09")]
    r = S.dividend_record(pd.DataFrame(rows, columns=["ticker", "ex_date", "value"]), "2026-12-24")
    assert r.loc["G", "raises"] == 14 and r.loc["G", "growth5"] == pytest.approx((16 / 11) ** 0.2 - 1)
    assert r.loc["C", "no_cut"] == 2 and r.loc["C", "raises"] == 0
    early = S.dividend_record(pd.DataFrame(rows, columns=["ticker", "ex_date", "value"]), "2026-10-01")
    assert early.loc["G", "raises"] == 13                       # 2026 is not over, so it is no cut


def _world():
    names = ["A", "B", "C", "D"]
    c = pd.DataFrame({t: np.full(280, 60.0) for t in names}, index=DAYS)
    w = {k: c.copy() for k in ("open", "high", "low", "close", "raw_close")} | {"volume": c * 0 + 1e6}
    secs = pd.DataFrame({"name": ["Aa Inc", "Bb Energy Partners LP", "Cc plc", "Dd Bank"], "sector": ["Tech", "Energy", "Tech", "Financial Services"], "industry": ["Software", "Oil & Gas Midstream", "Software", "Banks"], "market_cap": [60e9] * 4}, index=names)
    replies = {"A": reply(), "B": reply(), "C": reply(currency="EUR"), "D": reply()}
    replies["B"]["Highlights"]["EPSEstimateNextYear"] = 55            # still in pre-split dollars
    replies["B"]["SharesStats"]["SharesOutstanding"] = 5e9            # five times too many
    facts = pd.DataFrame([statements.facts(t, j, "2026-12-26") for t, j in replies.items()]).set_index("ticker")
    q = pd.DataFrame([r for t, j in replies.items() for r in statements.quarters(t, j)])
    e = pd.DataFrame([(t, d, d, a, 1.0) for t in names for d, a in zip(["2025-07-30", "2025-10-30", "2026-01-30", "2026-04-30", "2026-07-30", "2026-10-30", "2027-01-30"], [1, 1, 1.1, 1.2, 1.3, 1.5, 9])], columns=["ticker", "report_date", "period_end", "actual", "estimate"])
    d = pd.DataFrame([(t, f"{y}-06-01", 1.0) for t in names for y in range(2010, 2027)], columns=["ticker", "ex_date", "value"])
    return w, pd.Series(100.0, index=DAYS), secs, facts, q, e, d


def test_the_numbers_come_from_todays_price_and_wrong_ones_are_left_blank():
    x = S.table(*_world())
    a = x.loc["A"]
    assert (a["pe"], a["pe_next"], a["cap"]) == (12, 10, 60e9) and a["ev_ebitda"] == pytest.approx(70 / 12) and a["cash_yield"] == pytest.approx(4 / 60)
    assert a["eps_growth_q"] == pytest.approx(0.5) and a["eps_growth_prev"] == pytest.approx(0.3) and a["beats"] == 4 and a["covered"] == pytest.approx(4)
    assert np.isnan(x.loc["B", "pe_next"]) and np.isnan(x.loc["B", "cash_yield"]) and x.loc["B", "cap"] == 60e9 and x.loc["B", "kind"] == "Partnership"
    assert np.isnan(x.loc["C", "pe"]) and x.loc["C", "cap"] == 60e9          # reports in euros
    assert np.isnan(x.loc["D", "ev_ebitda"]) and x.loc["D", "pe"] == 12      # a bank


def test_every_screen_runs_on_blanks_and_buys_differ_from_shorts():
    x = S.table(*_world())
    hits = S.run(x)
    assert set(hits) == set(S.SCREENS) and hits["quality_dividend"].index.tolist() == ["A", "C", "D"]
    assert not any(len(h) for h in S.run(x.iloc[:0]).values())
    assert {s for _, s, *_ in S.SCREENS.values()} == {"buy", "short"}
    for _, _, _, cols, _, _ in S.SCREENS.values():
        assert set(cols) <= set(x.columns)


def test_unadjusted_splits_are_left_out():
    c = pd.DataFrame({"A": [10.0] * 5, "B": [10.0, 10, 1, 1, 1]})
    assert S.suspicious({"close": c}) == ["B"]


def test_dividends_are_put_in_todays_shares():
    a = pd.DataFrame({"ticker": "A", "ex_date": ["2025-01-01", "2026-01-01", "2026-06-01"], "type": ["dividend", "split", "dividend"], "value": [4.0, 4.0, 1.0]})
    assert J.split_adjusted(a)["value"].tolist() == [1.0, 1.0]


class Vendor:
    def __init__(self, used=0, bad=()): self.used, self.bad, self.asked = used, bad, []
    def api_usage(self): return self.used, 1000
    def _json(self, path):
        t = path.split("/")[1].split(".")[0]
        self.asked.append(t)
        if t in self.bad:
            raise RuntimeError
        return reply()


def test_fetching_keeps_to_the_allowance_and_carries_on(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "universe", lambda d: ["A", "B", "C"])
    go = lambda v, **k: F.run(str(tmp_path), v, reserve=0, today=dt.date(2026, 12, 26), sleep=lambda s: None, **k)
    assert go(Vendor(used=980)) == 2 and go(v := Vendor(bad=("C",))) == 0 and v.asked == ["C"]
    assert go(Vendor()) == 1 and go(Vendor()) == 0
    assert len(pd.read_parquet(tmp_path / "fundamentals" / "facts.parquet")) == 3 and len(pd.read_parquet(tmp_path / "fundamentals" / "quarters.parquet")) == 24


def test_the_file_and_the_log_are_written_once_a_day(tmp_path, monkeypatch):
    w = _world()
    x = S.table(*w).join(J.A.latest(w[0])[0]).join(J.T.latest(w[0])[0])
    monkeypatch.setattr(J, "build", lambda d: ("2026-12-24", x, S.run(x), {"stocks": 4, "with_facts": 4, "left_out": []}))
    J.run(str(tmp_path)); d = J.run(str(tmp_path))
    log = pd.read_parquet(tmp_path / "screens_log.parquet")
    assert not log.duplicated(["as_of", "screen", "ticker"]).any() and len(log) == sum(s["count"] for s in d["screens"])
    assert json.load(open(os.path.join(tmp_path, "screens.json")))["rows"]["A"]["yield"] == pytest.approx(2 / 60, abs=1e-4)


def test_a_stock_whose_split_is_recorded_on_the_wrong_day_is_left_out():
    b = pd.concat([pd.DataFrame({"ticker": t, "date": DAYS, "open": 10.0, "close": 10.0}) for t in ("A", "B")])
    b.loc[(b["ticker"] == "A") & (b["date"] < DAYS[200]), ["open", "close"]] = 20.0
    a = pd.DataFrame({"ticker": ["A", "B"], "ex_date": [DAYS[200]] * 2, "type": "split", "value": 2.0})
    assert J.mismatched(lambda name, **k: a if name.startswith("corp") else b, ["A", "B"], DAYS) == {"B"}
