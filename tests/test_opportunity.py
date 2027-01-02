"""Phase 2: outcomes are the engine's, features hold nothing from the future, doubtful prices are found, and the journal is never rewritten."""
import json

import numpy as np
import pandas as pd
import pytest

from barstore.lab import doubts as Q, endings as G, engine as E, listings as N
from barstore.opportunity import features as F, journal as J, movers as M, outcomes as O, store as DB, waves as W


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
    rows, rules, pool = J.candidates(signals(), RESULTS)
    assert {(r["n"], r["side"]) for r in rows} == {(22, "buy"), (14, "short")}                  # 25 is rejected, 63 cannot be judged, 36 short loses
    assert [r["ticker"] for r in rows if r["n"] == 22] == ["T0", "T2", "T3", "T4", "T5"] and all(x["named"] == 8 and x["takeover"] == 1 and x["written"] == 5 for x in rules)
    assert all(r["limits"] and r["evidence"] and r["grade"] in ("Ahead, may be luck", "Inconclusive") and r["stop"] == pytest.approx(-.1) for r in rows)
    why = {(p["n"], p["side"], p["ticker"]): p["why"] for p in pool}                          # everybody who was named is kept, with the reason
    assert len(pool) == 5 * 8 and {(p["n"], p["side"], p["ticker"]) for p in pool if p["taken"]} == {(r["n"], r["side"], r["ticker"]) for r in rows}
    assert "takeover" in why[(22, "buy", "T1")] and "most traded" in why[(22, "buy", "T7")] and "rejected" in why[(25, "buy", "T0")] and all(w for (n, s, t), w in why.items() if n in (25, 63))
    assert any("stand out from luck" in x for r in rows if r["n"] == 14 for x in r["limits"])


def test_what_is_written_stays_as_it_was():
    from barstore.system.rulebook import RESULTS
    rows, _, _ = J.candidates(signals(), RESULTS)
    a = J.write(None, rows, "2026-12-31T22:00:00+00:00")
    b = J.write(a, [{**rows[0], "stop": -.5}, {**rows[0], "as_of": "2027-01-04"}], "2027-01-04T22:00:00+00:00")
    assert len(b) == len(a) + 1 and b.iloc[:len(a)].equals(a) and json.loads(b["limits"].iloc[0])
    assert J.write(b, [], "x").equals(b)


def test_a_lead_has_the_result_its_own_page_shows():
    from barstore import plan as P
    days = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09"]
    b = pd.DataFrame({"open": [10, 10, 11, 12, 12, 13, 13.], "high": 14., "low": 9.5, "close": [10, 11, 12, 12, 13, 13, 12.]}, index=days)
    spy = b * 0 + 100
    log = pd.DataFrame([{"as_of": "2026-12-01", "side": s, "ticker": "AA", "name": "A", "source": "Tested short score" if s == "short" else "Daily Book", "stop": np.nan, "target": np.nan, "recorded_at": "2026-12-01T23:00:00+00:00"} for s in ("buy", "short")])
    none = log.iloc[:0].assign(track="", buy="", buy_name="")
    j = J.write(None, J.listed(log, none, none, none, 5, 10, 21), "x")
    mine, page = J.results(j, {"AA": b}, spy, pd.DataFrame()), P.trades(log, {"AA": b}, spy)
    assert [(x["ret"], x["status"], x["days"]) for x in mine] == [(x["ret"], x["status"], x["days"]) for x in page] and all(x["net"] < x["ret"] for x in mine)
    s = J.summary([{**r, **x} for r, x in zip(j.to_dict("records"), mine)])
    assert {x["side"] for x in s} == {"buy", "short"} and sum(x["closed"] + x["open"] for x in s) == 2


# ---- the review of 2026-12-31
def test_a_record_that_just_stops_is_not_a_company_that_left(tmp_path):
    days = [str(x.date()) for x in pd.bdate_range("2023-01-02", periods=60)]
    for i, d in enumerate(days):                                                              # GONE left on day 30; CUT went on after our prices stopped; HALT stopped, and nobody says why
        pd.DataFrame({"ticker": ["CUT", *(["GONE", "HALT"] if i <= 30 else [])], "finra_volume": 1e5}).to_parquet(tmp_path / f"{d}.parquet")
    last = pd.Series({"GONE~": days[30], "CUT~": days[30], "HALT": days[30], "OLD~": days[30], "NEW~": days[30], "HERE": days[-1]})
    e = G.find(last, days, tmp_path, {"NEW~": "GONE~"}).set_index("ticker")["kind"].to_dict()
    assert e == {"GONE~": G.PROVEN, "CUT~": G.FEED, "HALT": G.SILENT, "OLD~": G.BELIEVED, "NEW~": G.PROVEN}
    G.find(last, days, tmp_path).to_parquet(tmp_path / "endings.parquet")
    assert G.lost(tmp_path, ["GONE~", "CUT~", "HALT", "HERE", "OLD~"]).tolist() == [False, True, True, False, False]
    assert G.lost(tmp_path / "none", ["GONE~", "HALT"]).tolist() == [False, True]


def test_an_unresolved_ending_gives_no_outcome():
    w = market(holes=[(300, 400, 5), (300, 400, 6)])
    t, j, x = run(w, lost=np.arange(12) == 6)
    a, b = [(t == 290) & (j == k) for k in (5, 6)]
    assert x["state_21"][a][0] == O.ENDED and x["state_21"][b][0] == O.LOST and O.LOST not in O.USABLE
    assert np.isfinite(x["ret_21"][a][0]) and np.isnan(x["ret_21"][b][0]) and x["state_5"][b][0] == O.OK


def test_outcomes_find_their_stock_in_any_order(tmp_path):
    a = pd.DataFrame({"sid": [f"S{i}.2020-01-02" for i in range(50)], "ticker": [f"S{i}" for i in range(50)], "date": "2024-01-02", "sector": "A", "industry": "x", "price": np.arange(50.)})
    b = pd.DataFrame({"sid": a["sid"], "ticker": a["ticker"], "date": a["date"], "ret_21": np.arange(50.) / 100})
    for k in ("features", "outcomes"):
        (tmp_path / k).mkdir()
    a.to_parquet(tmp_path / "features/2024.parquet")
    save = lambda x: x.to_parquet(tmp_path / "outcomes/2024.parquet", index=False)
    save(b.sample(frac=1, random_state=3))
    z = DB.read(tmp_path, features=["price"], outcomes=["ret_21"], raw=True)
    assert (z["ret_21"] == z["price"] / 100).all() and DB.one(tmp_path, "S7", "2024-01-02")["outcomes"]["ret_21"] == .07
    for wrong in (b.iloc[1:], pd.concat([b, b.iloc[:1]]), b.assign(sid=b["sid"].replace("S3.2020-01-02", "S3.2023-05-01"))):
        save(wrong)
        with pytest.raises(DB.Mismatch):
            DB.read(tmp_path, features=["price"], outcomes=["ret_21"], raw=True)
    assert DB.sid("PARA_old9~", "1987-06-01") == "PARA.1987-06-01" and DB.sid("PARA", "2025-08-07T00") == "PARA.2025-08-07"


def test_an_evening_knows_nothing_later(world, monkeypatch):
    import os, sys
    monkeypatch.syspath_prepend(os.path.join(os.path.dirname(__file__), "..", "scripts"))
    import precompute_journal as PJ
    d, days = world
    root, day = str(d / "opp"), days[-30]
    x, D = PJ.evening(str(d), root, day)                                                      # thirty later sessions, filings and reports are in the files
    assert D.I[-1] == day and set(x["date"]) == {day}
    from barstore.system.detectors import Data
    full, _, _ = F.table(Data(str(d), start=days[0]), first=day)
    full = full[full["date"] == day].set_index("ticker")
    assert len(x) and np.allclose(x["r_21"].to_numpy(float), full.loc[x.index, "r_21"].to_numpy(float), rtol=1e-3, equal_nan=True)
    F.table(Data(str(d), start=days[0]), first=day)[0].to_parquet(os.path.join(root, "daily", f"{day}.parquet"))        # the old fault: later days in the evening's table
    with pytest.raises(RuntimeError):
        PJ.evening(str(d), root, day)
    with pytest.raises(RuntimeError):
        PJ.evening(str(d), root, "2099-01-01")


def test_a_lead_cannot_be_written_after_its_open():
    from barstore.system.rulebook import RESULTS
    rows = J.candidates(signals(), RESULTS)[0]
    assert J.opens_at("2026-12-31") == "2027-01-04T14:30:00+00:00"                            # New Year's Day and the weekend are skipped
    with pytest.raises(ValueError):
        J.write(None, rows, "2027-01-04T14:30:00+00:00")
    assert len(J.write(None, rows, "2027-01-04T14:00:00+00:00")) == len(rows)


def test_everybody_considered_is_kept_and_never_rewritten():
    from barstore.system.rulebook import RESULTS
    pool = J.candidates(signals(), RESULTS)[2]
    a = J.write_pool(None, pool, {"T0": "T0.2020-01-01"}, "2026-12-31T22:00:00+00:00")
    again = J.write_pool(a, [{**p, "taken": True, "why": ""} for p in pool] + [{**pool[0], "as_of": "2027-01-04"}], {}, "2027-01-04T22:00:00+00:00")
    assert len(a) == 40 and again.iloc[:40].equals(a) and len(again) == 41 and a["sid"].iloc[0] == "T0.2020-01-01"
    plan = {"as_of": "2026-12-31", "buys": [{"ticker": "A"}], "shorts": [], "left_out": [{"ticker": "B", "side": "buy", "why": "reports earnings soon"}]}
    book = pd.DataFrame({"as_of": "2026-12-31", "side": "long", "ticker": ["A", "B", "C"], "score": [3., 2., 1.]})
    ranked = {"as_of": "2026-12-31", "leads": [{"ticker": "X", "strength": 9.}], "ranked": [{"ticker": "X", "strength": 9.}, {"ticker": "Y", "strength": 8.}]}
    moves = {"as_of": "2026-12-31", "moves": [{"ticker": "U", "ret": .2, "reason": "deal", "label": "Takeover"}, {"ticker": "V", "ret": .05, "reason": "none", "label": ""}, {"ticker": "W", "ret": -.2, "reason": "none", "label": ""}]}
    c = J.considered(plan, book, ranked, book.iloc[:0].assign(strength=0.), {}, moves, {}, "2026-12-31", 5, 10, 21)
    got = {(x["source"], x["side"], x["ticker"]): (x["taken"], x["why"]) for x in c}
    assert got[("Morning plan", "buy", "A")] == (True, "") and got[("Morning plan", "buy", "B")] == (False, "reports earnings soon") and not got[("Morning plan", "buy", "C")][0]
    assert got[("Practice short, bigger names", "short", "X")][0] and not got[("Practice short, bigger names", "short", "Y")][0]
    assert "takeover" in got[("Jump fade", "short", "U")][1] and "less than 10%" in got[("Jump fade", "short", "V")][1] and ("Jump fade", "short", "W") not in got
    assert J.considered(plan, book, ranked, book.iloc[:0].assign(strength=0.), {}, moves, {}, "2027-01-04", 5, 10, 21) == []          # files of another evening are not used


def test_one_company_is_not_counted_twice():
    days = [str(x.date()) for x in pd.bdate_range("2024-01-01", periods=300)]
    c = 50 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, .02, 300)))
    old, new = bars("MSGS", c, days).iloc[:270], bars("MSGK", c, days)
    assert N.renamed(pd.concat([new, old, bars("ZZ", c[::-1], days)])) == {"MSGS": "MSGK"}
    full = lambda t, a, b, k=1.0: bars(t, c * k, days).iloc[a:b].assign(high=lambda x: x["close"], low=lambda x: x["close"], adjusted_close=lambda x: x["close"])
    d = pd.concat([full("EVLV~", 0, 200), full("IMBI~", 120, 290, 10.0)]).sort_values(["ticker", "date"])
    assert N.copies(d) == {"IMBI~": "EVLV~"}
    j, alias, start = N.joined(d, {"IMBI~": "EVLV~"}, days)
    assert alias == {"EVLV~": "IMBI~"} and not start and j["ticker"].unique().tolist() == ["EVLV~"] and len(j) == 290 and np.allclose(j["close"], c[:290])


# ---- potential and direction
def test_the_order_of_a_day():
    day = np.array(["a"] * 8 + ["b"] * 8)
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1] * 2, float)
    assert W.order(np.arange(16.), y, day).tolist() == [1.0, 1.0] and W.order(-np.arange(16.), y, day).tolist() == [0.0, 0.0] and W.order(np.zeros(16), y, day).tolist() == [.5, .5]


def test_weights_find_the_feature_that_matters():
    r = np.random.default_rng(0)
    X, day = r.uniform(-.5, .5, (6000, 4)).astype("float32"), np.repeat(np.arange(60), 100)
    y = (X[:, 2] + r.normal(0, .2, 6000) + day / 10 > day / 10).astype(float)
    y[:50] = np.nan
    w = W.learn(X, y, day)
    assert np.argmax(np.abs(w)) == 2 and w[2] > 5 * np.abs(np.delete(w, 2)).max()


def test_a_move_is_measured_both_ways():
    z = pd.DataFrame({"vol_21": [.01, .01, .05], "state_5": [O.OK, O.LOST, O.OK], "mfe_5": [.12, .5, .12], "mae_5": [-.02, 0, -.3]})
    f, own = W.moves(z, 5, False), W.moves(z, 5, True)
    assert f["up"].tolist()[0] == 1 and np.isnan(f["up"][1]) and f["down"].tolist()[2] == 1 and own["up"].tolist()[0] == 1 and own["up"].tolist()[2] == 0


def test_a_trade_that_hangs_on_an_unproven_price_is_not_averaged(world):
    import types
    from barstore.system.detectors import Data
    from barstore.system import measure as Y
    d, days = world
    D = Data(str(d), start=days[0])
    sig = np.zeros((D.T, D.N), bool)
    sig[400, :3] = True
    s = types.SimpleNamespace(n=1, name="x", side=1, sig=sig, hold=21, stop=None, target=None, world=None, goal=None)
    D.doubted = np.zeros((D.T + 1, D.N), int)
    D.doubted[411:, 0] = 1                                                                   # the price of day 410 of the first stock cannot be trusted
    z = Y.traded(D, s, first=days[0]).set_index("ticker")["counted"]
    assert not z[D.cols[0]] and z[D.cols[1]] and z[D.cols[2]]
