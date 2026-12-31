"""Phase 2: outcomes are the engine's, features hold nothing from the future, doubtful prices are found, and the journal is never rewritten."""
import json

import numpy as np
import pandas as pd
import pytest

from barstore.lab import doubts as Q, engine as E, listings as N
from barstore.opportunity import features as F, journal as J, movers as M, outcomes as O


def market(T=400, S=12, seed=3, holes=()):
    r = np.random.default_rng(seed)
    c = 50 * np.exp(np.cumsum(r.normal(0, .03, (T, S)), 0))
    o = c * np.exp(r.normal(0, .01, (T, S)))
    h, l = np.maximum(o, c) * (1 + abs(r.normal(0, .01, (T, S)))), np.minimum(o, c) * (1 - abs(r.normal(0, .01, (T, S))))
    w = {"open": o, "high": h, "low": l, "close": c}
    for a, b, j in holes:
        for v in w.values():
            v[a:b, j] = np.nan
    return {**w, "later": O.next_open(o), "atr": np.full((T, S), np.nan)}


def run(w, **k):
    ok = np.isfinite(w["close"])
    t, j = np.nonzero(ok)
    spy = {"open": w["open"][:, 0], "close": w["close"][:, 0]}
    return t, j, O.follow(w, t, j, spy, **k)


@pytest.mark.parametrize("h", [1, 5, 21, 63, 252])
def test_outcomes_are_the_engines_trades(h):
    w = market(holes=[(100, 104, 2), (150, 151, 3), (200, 230, 4), (300, 400, 5)])            # short halts, a long one, and a company that is gone
    t, j, x = run(w)
    at = {(a, b): i for i, (a, b) in enumerate(zip(t, j))}
    n = 0
    for day in range(0, 390, 7):
        s = np.zeros(w["close"].shape, bool)
        s[day] = np.isfinite(w["close"][day])
        for z in E.simulate(w, s, 1, out=E.Exit(days=h - 1), cost=0.0).itertuples():          # the engine counts the sessions after the entry day
            i = at[(z.t, z.j)]
            state = x[f"state_{h}"][i]
            if z.how == "open":
                assert state == O.PENDING
                continue
            n += 1
            assert state == {"time": O.OK, "late": O.HALT, "stopped trading": O.ENDED}[z.how]
            late = z.gross if z.how == "late" else 0.0                                        # the holder of a halted stock also lives through the price it reopens at
            assert x[f"ret_{h}"][i] == pytest.approx(z.gross, abs=1e-5)
            assert x[f"mfe_{h}"][i] == pytest.approx(max(z.best, late), abs=1e-5) and x[f"mae_{h}"][i] == pytest.approx(min(z.worst, late), abs=1e-5)
    assert n > 100


def test_outcomes_agree_with_the_signal_labs_forward_returns():
    w = market()
    t, j, x = run(w)
    days = [f"d{i:04d}" for i in range(len(w["close"]))]
    rows = pd.DataFrame({"ticker": [f"S{b:02d}" for b in j], "date": [days[a] for a in t], "open": w["open"][t, j], "close": w["close"][t, j]})
    f = E.forward_returns(rows, [1, 10, 63], days)
    for h in (1, 10, 63):
        assert np.allclose(f[f"fwd_{h}d"], x[f"ret_{h}"], atol=1e-5, equal_nan=True)


def test_first_day_a_level_is_reached():
    c = np.array([[100.], [100.], [104.], [111.], [88.], [79.], [100.]])
    w = {"open": c.copy(), "high": c + 1, "low": c - 1, "close": c}
    w["later"] = O.next_open(w["open"])
    x = O.follow(w, np.array([0]), np.array([0]), {"open": c[:, 0], "close": c[:, 0]}, horizons=(1, 3, 5))
    assert (x["up_5"][0], x["up_10"][0], x["up_20"][0], x["dn_5"][0], x["dn_10"][0], x["dn_20"][0], x["dn_30"][0]) == (2, 3, 0, 4, 4, 5, 0)
    assert x["mfe_3"][0] == pytest.approx(.12) and x["mae_5"][0] == pytest.approx(-.22) and x["above_5"][0] == pytest.approx(.4) and x["seen"][0] == 5


def test_a_doubtful_day_spoils_only_what_crosses_it():
    w = market()
    bad = np.zeros(w["close"].shape, bool)
    bad[50, 1] = True
    t, j, x = run(w, doubt=bad)
    s = lambda day, h: x[f"state_{h}"][(t == day) & (j == 1)][0]
    assert s(44, 5) == O.OK and s(45, 5) == O.DOUBT and s(48, 1) == O.OK and s(48, 3) == O.DOUBT and s(49, 21) == O.OK          # bought at the open of day 50: the step into it is not part of the trade
    assert (x["state_21"][j != 1] != O.DOUBT).all()


def test_a_missing_last_day_needs_proof_of_a_halt():
    w = market(holes=[(100, 101, 2)])
    no = np.zeros(w["close"].shape, bool)
    no[100, 2] = True
    for proof, want in ((None, O.HALT), (no, O.GAP)):
        t, j, x = run(w, unproven=proof)
        assert x["state_5"][(t == 95) & (j == 2)][0] == want and x["state_10"][(t == 95) & (j == 2)][0] == O.OK
    assert x["state_5"][(t == 99) & (j == 2)][0] == O.NO_OPEN and O.GAP not in O.USABLE


def test_the_group_mean_leaves_the_stock_itself_out():
    out = {"ret_1": np.array([.1, .2, .6, .5]), "state_1": np.zeros(4, int)}
    O.against(out, np.zeros(4, int), {"ind": (np.array([0, 0, 0, -1]), 2)}, horizons=(1,))
    assert out["ind_1"][0] == pytest.approx(.1 - .4) and np.isnan(out["ind_1"][3])


# ---- features
@pytest.fixture(scope="module")
def world(tmp_path_factory):
    d = tmp_path_factory.mktemp("w")
    days = [str(x.date()) for x in pd.bdate_range("2015-01-01", periods=620)]
    r, rows, names = np.random.default_rng(1), [], [f"S{i:02d}" for i in range(60)] + ["SPY"]
    for t in names:
        c = 50 * np.exp(np.cumsum(r.normal(0, .02, len(days))))
        o = c * np.exp(r.normal(0, .005, len(days)))
        rows.append(pd.DataFrame({"ticker": t, "date": days, "open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * .99, "close": c, "volume": r.integers(1, 4, len(days)) * 1e6}))
    b = pd.concat(rows, ignore_index=True)
    split = (b["ticker"] == "S01") & (b["date"] < days[560])                            # a 4 for 1 split late in the data, and a dividend before it that the vendor states in new shares
    b.loc[split, ["open", "high", "low", "close"]] *= 4
    b.to_parquet(d / "bars.parquet")
    pd.DataFrame([("S01", days[560], "split", 4.0), ("S01", days[300], "dividend", .2)], columns=["ticker", "ex_date", "type", "value"]).to_parquet(d / "corporate_actions.parquet")
    pd.DataFrame({"ticker": names, "type": ["common"] * 60 + ["etf"], "sector": ["A", "B"] * 30 + [None], "industry": ["x", "y", "z"] * 20 + [None], "first_date": days[0], "last_date": days[-1]}).to_parquet(d / "securities.parquet")
    q = pd.DataFrame([{"ticker": t, "quarter": e, "filed": str((pd.Timestamp(e) + pd.Timedelta(days=40)).date()), "currency": "JPY" if t == "S05" else "" if e == "2016-09-30" else "USD", **{k: float(r.uniform(1e7, 5e7)) for k in
                       ("revenue", "gross_profit", "operating_income", "net_income", "free_cash", "assets", "debt", "shares")}} for t in names[:60] for e in ("2015-03-31", "2015-06-30", "2015-09-30", "2015-12-31", "2016-03-31", "2016-06-30", "2016-09-30")])
    (d / "fundamentals").mkdir(); (d / "flow").mkdir(); (d / "macro").mkdir()
    q.to_parquet(d / "fundamentals/quarters.parquet")
    pd.DataFrame([{"ticker": t, "report_date": str((pd.Timestamp(e) + pd.Timedelta(days=30)).date()), "period_end": e, "timing": "AfterMarket", "actual": float(r.normal()), "estimate": 0.0} for t in names[:60] for e in ("2015-06-30", "2015-12-31", "2016-06-30")]).to_parquet(d / "earnings.parquet")
    pd.DataFrame([{"settlement_date": days[k], "available_from": days[k + 7], "ticker": t, "short_interest": float(r.uniform(1e5, 1e6)), "prev_short_interest": 5e5, "finra_days_to_cover": 2.0} for t in names[:60] for k in range(0, 600, 10)]).to_parquet(d / "flow/short_interest.parquet")
    pd.DataFrame([{"ticker": t, "filing_date": days[k], "txn_date": days[k - 2], "owner_cik": str(k), "code": "P", "shares": 1000.0, "price": 50.0} for t in names[:9] for k in (400, 500, 590)] + [{"ticker": "S03", "filing_date": None, "txn_date": days[5], "owner_cik": "1", "code": "P", "shares": 1e4, "price": 50.0}]).to_parquet(d / "insider.parquet")
    pd.DataFrame([{"ticker": t, "date": x, "count": 3, "tone": .1} for t in names[:5] for x in days]).to_parquet(d / "sentiment.parquet")
    pd.DataFrame([{"series": s, "date": x, "value": 2 + i / 1000, "available": x, "source": "t"} for s in ("VIX", "UST10Y", "DXY", "BAA_SPREAD") for i, x in enumerate(days)]).to_parquet(d / "macro/series.parquet")
    return d, days


def test_features_are_the_same_when_the_future_is_cut_off(world):
    from barstore.system.detectors import Data
    d, days = world
    whole, _, _ = F.table(Data(str(d), start=days[0]), first=days[300])
    assert set(F.WHAT) <= set(whole) and whole["r_252"].notna().any() and whole["cap"].notna().any() and whole["ins_buy"].notna().any()
    for k in (420, 520):
        cut, _, _ = F.table(Data(str(d), start=days[0], end=days[k]), first=days[k])
        same = whole[whole["date"] == days[k]].reset_index(drop=True)
        assert len(cut) == len(same) > 40 and list(cut["ticker"]) == list(same["ticker"])
        for f in F.WHAT:
            assert np.allclose(cut[f], same[f], rtol=2e-3, atol=2e-5, equal_nan=True), f


def test_yen_are_not_set_against_a_dollar_price(world):
    from barstore.system.detectors import Data
    d, days = world
    x, _, _ = F.table(Data(str(d), start=days[0]), first=days[560], only=("profit_y", "margin", "cap"))
    x = x[x["date"] == days[560]]
    yen = x["ticker"] == "S05"
    assert x.loc[yen, "profit_y"].isna().all() and x.loc[yen, "margin"].notna().all() and x.loc[~yen, "profit_y"].notna().all()          # a quarter without a currency takes the one before


def test_a_filing_counts_from_the_session_after_it(world):
    from barstore.system.detectors import Data
    d, days = world
    x, _, _ = F.table(Data(str(d), start=days[0]), first=days[250], only=("filing_age", "e_age"))
    one = x[x["ticker"] == "S02"].set_index("date")["filing_age"]
    filed = str((pd.Timestamp("2016-06-30") + pd.Timedelta(days=40)).date())
    after = next(z for z in days if z > filed)
    assert one[after] == 0 and one[days[days.index(after) - 1]] > 20


# ---- whose prices, and which days to doubt
def bars(t, c, days, v=2e6):
    return pd.DataFrame({"ticker": t, "date": days, "open": c, "close": c, "volume": v})


def test_foreign_shares_reused_symbols_and_double_records():
    days = [str(x.date()) for x in pd.bdate_range("2015-01-01", periods=1000)]
    c = np.linspace(40, 60, 1000)
    abroad = bars("KW~", c, days).iloc[[i for i in range(1000) if i % 45]]
    us, again = bars("US~", c * 1.3, days), pd.concat([bars("PARA", c, days).iloc[:500], bars("PARA", c / 9, days).iloc[800:]])
    twin = bars("USQ~", c * 1.3, days).iloc[300:]
    out, ends = N.foreign(pd.concat([abroad, us]), days)
    assert out == {"KW~"} and not ends
    assert N.reused(again, days) == {"PARA": days[800]} and N.reused(us, days) == {}
    assert N.doubles(pd.concat([us, twin])) == {"USQ~": "US~"}
    stray = pd.concat([us.iloc[:600], us.iloc[700:710]])
    assert N.foreign(stray, days)[1] == {"US~": days[700]}
    bad = us.assign(open=lambda x: x["open"].where(~x["date"].isin([days[50], days[90], days[200]]), 8.0))
    assert list(bad.loc[N.wrong_opens(bad), "date"]) == [days[50], days[90], days[200]] and not N.wrong_opens(bad.iloc[:80]).any()


def test_finra_tells_a_halt_from_a_missing_row(tmp_path):
    days = [str(x.date()) for x in pd.bdate_range("2023-01-02", periods=12)]
    on = np.ones((12, 3), bool)
    on[5] = False
    for i, d in enumerate(days):
        names = ["AAA", "BBB"] if i != 5 else ["BBB"]
        pd.DataFrame({"ticker": names, "finra_volume": 1e5}).to_parquet(tmp_path / f"{d}.parquet")
    g = Q.gaps(on, np.ones_like(on), days, ["AAA", "BBB", "CCC"], tmp_path).set_index("ticker")["kind"].to_dict()
    assert g == {"AAA": "halt", "BBB": "hole", "CCC": "gap"}


def test_a_calm_stock_cannot_halve_on_ordinary_volume():
    r = np.random.default_rng(0)
    c = 50 * np.exp(np.cumsum(r.normal(0, .01, (80, 6)), 0))
    v = np.full((80, 6), 2e6)
    c[60:, 1] *= .5                                     # nothing traded more: a missing split
    c[60:, 2] *= .5
    v[60, 2] = 4e7                                      # a crash everybody traded
    t, j = np.nonzero(Q.jumps(c, c, v))
    assert list(zip(t, j)) == [(60, 1)]


# ---- big moves
def test_the_profile_uses_places_of_the_day_and_needs_most_of_them():
    z = pd.DataFrame({"date": ["a"] * 5, "x": [1, 2, 3, 4, 5.], "y": [5, 4, 3, 2, np.nan]})
    s = M.score(z, [{"feature": "x", "end": "high"}, {"feature": "y", "end": "low"}])
    assert s.iloc[3] > s.iloc[2] > s.iloc[0] and np.isnan(s.iloc[4])
    c = pd.DataFrame([{"feature": f, "end": "high", "lean": .02, "lean_low": .01, "lean_high": .03, "lean_p": .01, "ret": .01, "ret_p": p} for f, p in (("r_21", .01), ("r_63", .01), ("r_126", .01), ("si", .2), ("adx", .01))])
    assert [x["feature"] for x in M.pick(c, 1)] == ["r_21", "r_63", "adx"] and M.pick(c, -1) == []


# ---- the journal
def signals(new=8):
    now = [{"t": f"T{i}", "d": "2026-12-31", "entry": "2027-01-04", "new": i < new, "stop": 9.0, "target": None, "out": "2027-02-01", "so_far": None} for i in range(9)]
    return {"as_of": "2026-12-31", "rules": [{"n": n, "side": s, "name": f"rule {n}", "rule": "words", "hold": 21, "now": now} for n, s in ((22, "buy"), (25, "buy"), (14, "short"), (63, "buy"), (36, "short"))],
            "stocks": {f"T{i}": {"p": 10.0, "dollars": 1e8 - i, "held": i == 1, "name": f"Co {i}", "industry": "x"} for i in range(9)}}


def test_only_rules_with_something_to_show_make_candidates():
    from barstore.system.rulebook import RESULTS
    rows, rules = J.candidates(signals(), RESULTS)
    assert {(r["n"], r["side"]) for r in rows} == {(22, "buy"), (14, "short")}                  # 25 is rejected, 63 cannot be judged, 36 short loses
    assert [r["ticker"] for r in rows if r["n"] == 22] == ["T0", "T2", "T3", "T4", "T5"] and all(x["named"] == 8 and x["takeover"] == 1 and x["written"] == 5 for x in rules)
    assert all(r["limits"] and r["evidence"] and r["grade"] in ("Promising", "Inconclusive") and r["stop"] == pytest.approx(-.1) for r in rows)
    assert any("stand out from luck" in x for r in rows if r["n"] == 14 for x in r["limits"])


def test_what_is_written_stays_as_it_was():
    from barstore.system.rulebook import RESULTS
    rows, _ = J.candidates(signals(), RESULTS)
    a = J.write(None, rows, "2026-12-31T22:00")
    b = J.write(a, [{**rows[0], "stop": -.5}, {**rows[0], "as_of": "2027-01-04"}], "2027-01-05T22:00")
    assert len(b) == len(a) + 1 and b.iloc[:len(a)].equals(a) and json.loads(b["limits"].iloc[0])
    assert J.write(b, [], "x").equals(b)


def test_a_lead_has_the_result_its_own_page_shows():
    from barstore import plan as P
    days = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09"]
    b = pd.DataFrame({"open": [10, 10, 11, 12, 12, 13, 13.], "high": 14., "low": 9.5, "close": [10, 11, 12, 12, 13, 13, 12.]}, index=days)
    spy = b * 0 + 100
    log = pd.DataFrame([{"as_of": "2026-12-01", "side": s, "ticker": "AA", "name": "A", "source": "Tested short score" if s == "short" else "Daily Book", "stop": np.nan, "target": np.nan, "recorded_at": "x"} for s in ("buy", "short")])
    none = log.iloc[:0].assign(track="", buy="", buy_name="")
    j = J.write(None, J.listed(log, none, none, none, 5, 10, 21), "x")
    mine, page = J.results(j, {"AA": b}, spy, pd.DataFrame()), P.trades(log, {"AA": b}, spy)
    assert [(x["ret"], x["status"], x["days"]) for x in mine] == [(x["ret"], x["status"], x["days"]) for x in page] and all(x["net"] < x["ret"] for x in mine)
    s = J.summary([{**r, **x} for r, x in zip(j.to_dict("records"), mine)])
    assert {x["side"] for x in s} == {"buy", "short"} and sum(x["closed"] + x["open"] for x in s) == 2
