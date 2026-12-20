"""The Daily Book: composite selection, construction, hedge and replay."""
import numpy as np
import pandas as pd
import pytest

from barstore.book import construct as C
from barstore.book.composite import (Candidate, composite, group_of, select, select_sided,
                                     selected_by_leg, selected_candidates)
from barstore.book.replay import book_returns, open_to_open, score, spy_open_to_open

DATES = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2020-01-01", periods=300)]


def _day(date, n=300, seed=0, sectors=("A", "B", "C")):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"date": date, "ticker": [f"T{i:03d}" for i in range(n)],
                         "score": rng.normal(size=n),
                         "sector": [sectors[i % len(sectors)] for i in range(n)],
                         "beta": 1.0})


def test_unconstrained_picks_100_each_side_equal_weight():
    pos = C.unconstrained(_day("2020-01-02"), n=100, sector_cap=100)
    assert (pos["side"] == "long").sum() == 100 and (pos["side"] == "short").sum() == 100
    assert pos.loc[pos.side == "long", "weight"].sum() == pytest.approx(1.0)
    assert pos.loc[pos.side == "short", "weight"].sum() == pytest.approx(-1.0)
    d = _day("2020-01-02")
    top = set(d.nlargest(100, "score")["ticker"])
    assert set(pos.loc[pos.side == "long", "ticker"]) == top


def test_sector_cap_limits_names_per_sector():
    d = _day("2020-01-02", sectors=("A", "B", "C", "D", "E", "F"))
    d.loc[d["sector"] == "A", "score"] += 10          # sector A dominates the top
    pos = C.unconstrained(d, n=100, sector_cap=25)
    longs = pos[pos.side == "long"]
    assert longs.groupby("sector").size()["A"] == 25
    assert len(longs) == 100


def test_sector_neutral_matches_long_and_short_by_sector():
    d = _day("2020-01-02", sectors=("A", "A", "B", "C"))   # A is half the universe
    d.loc[d["sector"] == "A", "score"] += 10
    pos = C.sector_neutral(d, n=100)
    by = pos.groupby(["sector", "side"])["weight"].sum().unstack()
    assert (by["long"] + by["short"]).abs().max() == pytest.approx(0.0, abs=1e-12)
    assert pos[pos.side == "long"].groupby("sector").size()["A"] == 50


def test_allocation_is_largest_remainder_and_capped():
    a = C._allocate(pd.Series({"A": 10, "B": 10, "C": 10}), 100)
    assert a.to_dict() == {"A": 5, "B": 5, "C": 5}           # capped at half of each sector
    a = C._allocate(pd.Series({"A": 1000, "B": 500, "C": 500}), 100)
    assert a.sum() == 100 and a["A"] == 50


def test_hedge_zeroes_beta():
    d = _day("2020-01-02")
    d["beta"] = np.linspace(0.5, 2.0, len(d))
    pos = C.unconstrained(d, n=100, sector_cap=100)
    h = C.hedge(pos)
    book_beta = (pos["weight"] * pos["beta"]).sum() + h.iloc[0] * 1.0
    assert book_beta == pytest.approx(0.0, abs=1e-12)


def test_open_to_open_uses_next_two_opens_only():
    bars = pd.DataFrame({"ticker": "X", "date": DATES[:5],
                         "open": [100, 110, 121, 100, 50.0]})
    r = open_to_open(bars, clip=None).set_index("date")["ret"]
    assert r[DATES[0]] == pytest.approx(121 / 110 - 1)   # decided at t, held t+1 -> t+2
    assert DATES[3] not in r.index and DATES[4] not in r.index


def test_no_lookahead_book_ignores_future_changes():
    """Changing prices after t+2 must not change the return booked against t."""
    bars = pd.DataFrame({"ticker": "X", "date": DATES[:6],
                         "open": [100, 110, 121, 130, 140, 150.0]})
    a = open_to_open(bars, clip=None).set_index("date")["ret"]
    bars.loc[5, "open"] = 1.0
    b = open_to_open(bars, clip=None).set_index("date")["ret"]
    assert a[DATES[0]] == b[DATES[0]] and a[DATES[1]] == b[DATES[1]]


def test_book_returns_splits_sides_and_hedge():
    pos = pd.DataFrame({"date": DATES[0], "ticker": ["L", "S"], "sector": "A", "beta": 1.0,
                        "side": ["long", "short"], "weight": [1.0, -1.0]})
    rets = pd.DataFrame({"date": DATES[0], "ticker": ["L", "S"], "ret": [0.02, -0.01]})
    spy = pd.Series({DATES[0]: 0.005})
    out = book_returns(pos, rets, spy, pd.Series({DATES[0]: -0.5}))
    row = out.iloc[0]
    assert row["long"] == pytest.approx(0.02) and row["short"] == pytest.approx(0.01)
    assert row["hedge"] == pytest.approx(-0.0025)
    assert row["total"] == pytest.approx(0.0275)


def test_score_counts_and_pass_bar():
    idx = DATES[:260]
    rng = np.random.default_rng(1)
    daily = pd.Series(0.002 + 0.002 * rng.normal(size=260), index=idx)
    spy = pd.Series(rng.normal(scale=0.01, size=260), index=idx)
    regime = pd.Series(["up", "down"] * 130, index=idx)
    sc = score(daily, spy, regime)
    assert sc.passed and sc.sharpe > 1.5 and abs(sc.net_beta) < 0.2
    bad = score(-daily, spy, regime)
    assert not bad.passed and any("Sharpe" in r for r in bad.reasons)


def _panel(n_dates=400, n=60, informative=True, seed=0):
    rng = np.random.default_rng(seed)
    dates = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2015-01-01", periods=n_dates)]
    rows = []
    for d in dates:
        x = rng.normal(size=n)
        noise = rng.normal(scale=0.02, size=n)
        fwd = (0.01 * x if informative else 0) + noise
        rows.append(pd.DataFrame({"date": d, "ticker": [f"T{i}" for i in range(n)],
                                  "sig": x, "junk": rng.normal(size=n),
                                  "w_fwd_2": fwd, "w_fwd_5": fwd}))
    p = pd.concat(rows, ignore_index=True)
    regime = pd.Series(["up", "down"] * (n_dates // 2), index=dates)
    return p, regime


def test_select_keeps_informative_signal_and_drops_noise():
    p, regime = _panel()
    cands = [Candidate("good", "sig", 1, "price_volume"),
             Candidate("noise", "junk", 1, "price_volume"),
             Candidate("wrong_way", "sig", -1, "price_volume")]
    sel = select(p, cands, regime)
    chosen = {c.name for c in selected_candidates(sel)}
    assert chosen == {"good"}


def test_selection_reads_only_the_panel_it_is_given():
    """Train selection on a slice: the test rows (here made perfectly predictive the
    other way) cannot influence the choice."""
    p, regime = _panel()
    train_dates = sorted(p["date"].unique())[:200]
    train = p[p["date"].isin(train_dates)]
    cands = [Candidate("good", "sig", 1, "price_volume")]
    a = select(train, cands, regime)
    p2 = p.copy()
    test = ~p2["date"].isin(train_dates)
    p2.loc[test, ["w_fwd_2", "w_fwd_5"]] = -p2.loc[test, ["w_fwd_2", "w_fwd_5"]].to_numpy()
    b = select(p2[p2["date"].isin(train_dates)], cands, regime)
    pd.testing.assert_frame_equal(a, b)


def test_reversal_signals_share_one_group():
    assert group_of(Candidate("reversal_1d", "ret_1d", -1, "price_volume")) == "reversal"
    assert group_of(Candidate("reversal_10d", "ret_10d", -1, "price_volume")) == "reversal"
    assert group_of(Candidate("low_beta", "beta", -1, "price_volume")) == "price_volume"


def test_composite_weighs_groups_equally():
    p, _ = _panel(n_dates=2)
    p["r1"], p["r2"], p["r3"] = p["sig"], p["sig"], -p["sig"]
    chosen = [Candidate("reversal_1d", "r1", 1, "price_volume"),
              Candidate("reversal_5d", "r2", 1, "price_volume"),
              Candidate("other", "r3", 1, "lottery")]
    c = composite(p, chosen)
    # two reversal signals (one group) against one lottery signal cancel (up to the
    # 1/n asymmetry of percentile ranks); with per-signal weighting they would not
    assert c["score"].abs().max() <= 1 / 60 + 1e-12


def test_hedge_clips_absurd_betas():
    d = _day("2020-01-02")
    pos = C.unconstrained(d, n=100, sector_cap=100)
    pos.loc[pos.index[0], "beta"] = 50_000.0          # a bad print, not a real beta
    h = C.hedge(pos).iloc[0]
    assert abs(h) < 0.05


def test_select_sided_judges_each_leg_on_its_own():
    """A signal whose information sits only in its top fifth passes on the long leg and
    not on the short leg."""
    p, regime = _panel(informative=False)
    r = p.groupby("date")["sig"].rank(pct=True)
    # top fifth +1%, middle three fifths pay for it: the ranked-set mean stays put and
    # the bottom fifth sits exactly on it
    p.loc[r > 0.8, ["w_fwd_2", "w_fwd_5"]] += 0.01
    p.loc[(r > 0.2) & (r <= 0.8), ["w_fwd_2", "w_fwd_5"]] -= 0.01 / 3
    sel = select_sided(p, [Candidate("top_only", "sig", 1, "price_volume")], regime)
    assert {c.name for c in selected_by_leg(sel, "long")} == {"top_only"}
    assert selected_by_leg(sel, "short") == []


def test_side_scores_pick_each_side_from_its_own_score_and_drop_conflicts():
    d = _day("2020-01-02", n=300)
    d["score_long"] = d["score"]
    d["score_short"] = -d["score"]          # the best longs are also the "worst" shorts
    d.loc[d.index[150:], "score_short"] = d.loc[d.index[150:], "score"]
    pos = C.unconstrained(d.drop(columns="score"), n=100, sector_cap=100)
    assert not pos.groupby("ticker")["side"].nunique().gt(1).any()
    assert pos.loc[pos.side == "long", "weight"].sum() == pytest.approx(1.0)
    assert pos.loc[pos.side == "short", "weight"].sum() == pytest.approx(-1.0)


def test_industry_gate_splits_by_industry_strength_within_sector():
    d = pd.DataFrame({"date": "2020-01-02", "ticker": list("abcdefgh"),
                      "sector": ["A"] * 4 + ["B"] * 4,
                      "industry": ["a1", "a1", "a2", "a2", "b1", "b1", "b1", "b1"],
                      "ind_mom_6_1": [-0.1, -0.1, 0.2, 0.2, 0.3, 0.3, 0.3, np.nan],
                      "score_long": 1.0, "score_short": 1.0})
    g = C.industry_gate(d).set_index("ticker")
    assert g.loc[["a", "b"], "score_long"].isna().all()           # weak industry: no longs
    assert g.loc[["a", "b"], "score_short"].notna().all()
    assert g.loc[["c", "d"], "score_short"].isna().all()          # strong industry: no shorts
    assert g.loc[["e", "f", "g", "h"], ["score_long", "score_short"]].notna().all().all()
