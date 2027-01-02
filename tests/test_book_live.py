"""The Daily Book on probation: build, journal, score, summarise."""
import numpy as np
import pandas as pd
import pytest

from barstore.book import live as L
from barstore.book.composite import Candidate

D0, D1, D2, D3 = "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"


def _today(n=400, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"date": D0, "ticker": [f"T{i:03d}" for i in range(n)],
                         "sig": rng.normal(size=n), "sector": [("A", "B", "C", "D")[i % 4] for i in range(n)],
                         "beta": rng.uniform(0.5, 1.5, size=n),
                         "cap": np.where(np.arange(n) < 200, 5e9, 1e9)})


CANDS = {"all": [Candidate("good", "sig", 1, "price_volume")],
         "large": [Candidate("good", "sig", 1, "price_volume")]}


def test_build_books_makes_every_universe_and_variant_with_a_hedge_row():
    j = L.build_books(_today(), CANDS, D0)
    assert set(map(tuple, j[["universe", "variant"]].drop_duplicates().to_numpy())) == {
        ("all", "sector_neutral"), ("all", "unconstrained"),
        ("large", "sector_neutral"), ("large", "unconstrained")}
    one = j[(j.universe == "all") & (j.variant == "unconstrained")]
    assert (one.side == "long").sum() == 100 and (one.side == "short").sum() == 100
    hedge = one[one.side == "hedge"]
    assert len(hedge) == 1 and hedge["ticker"].iloc[0] == "SPY"
    beta = (one.weight * one.beta).sum()
    assert beta == pytest.approx(0.0, abs=1e-9)          # hedge row has beta 1
    large = j[(j.universe == "large") & (j.side != "hedge")]
    assert large["ticker"].str[1:].astype(int).max() < 200   # only names worth $2B+


def test_longs_are_the_top_of_the_score():
    t = _today()
    j = L.build_books(t, {"all": CANDS["all"]}, D0)
    longs = set(j[(j.variant == "unconstrained") & (j.side == "long")]["ticker"])
    # within each sector (25-name cap per side), the longs are that sector's best names
    for _, g in t.groupby("sector"):
        picked = g[g.ticker.isin(longs)]
        rest = g[~g.ticker.isin(longs)]
        assert len(picked) and picked["sig"].min() > rest["sig"].max()


def test_journal_never_rewrites_a_past_day():
    a = L.build_books(_today(seed=1), {"all": CANDS["all"]}, D0)
    b = L.build_books(_today(seed=2), {"all": CANDS["all"]}, D1)
    j = L.append_journal(None, a)
    j = L.append_journal(j, b)
    again_d0 = L.build_books(_today(seed=3), {"all": CANDS["all"]}, D0)
    assert L.append_journal(j, again_d0).equals(j)               # older day ignored
    redo = L.build_books(_today(seed=4), {"all": CANDS["all"]}, D1)
    j2 = L.append_journal(j, redo)                               # latest day replaced
    pd.testing.assert_frame_equal(j2[j2.as_of == D0].reset_index(drop=True),
                                  j[j.as_of == D0].reset_index(drop=True))
    assert len(j2[j2.as_of == D1]) == len(redo)


def test_score_track_books_next_open_to_following_open():
    j = pd.DataFrame({"as_of": D0, "universe": "all", "variant": "unconstrained",
                      "ticker": ["L", "S", "SPY"], "side": ["long", "short", "hedge"],
                      "weight": [1.0, -1.0, -0.2], "sector": ["A", "A", ""],
                      "beta": [1.0, 1.2, 1.0], "score": [1.0, -1.0, np.nan]})
    rets = pd.DataFrame({"date": D0, "ticker": ["L", "S"], "ret": [0.03, 0.01]})
    spy = pd.Series({D0: 0.01})
    t = L.score_track(j, rets, spy)
    r = t.iloc[0]
    assert r["long"] == pytest.approx(0.03) and r["short"] == pytest.approx(-0.01)
    assert r["hedge"] == pytest.approx(-0.002) and r["total"] == pytest.approx(0.018)
    assert r["n_long"] == 1 and r["n_short"] == 1
    # a day whose return is not known yet (no SPY open-to-open) is not scored
    assert L.score_track(j.assign(as_of=D3), rets.assign(date=D3), spy).empty


def test_summary_and_probation_review():
    days = pd.bdate_range("2026-01-01", periods=70).strftime("%Y-%m-%d")
    t = pd.DataFrame({"as_of": days, "total": [0.002, -0.001] * 35, "spy": 0.0})
    s = L.summary(t.head(10))
    assert s["days"] == 10 and s["status"] == L.STATUS and s["review_in"] == 50
    assert s["sharpe"] is None                                    # too few days
    s = L.summary(t)
    assert s["pos_days"] == pytest.approx(0.5) and s["status"] == L.STATUS   # < 55%
    t2 = t.assign(total=[0.002, 0.002, -0.001] * 23 + [0.002])
    assert L.summary(t2)["status"] == L.REVIEW                    # a person decides: nothing becomes "Live" by itself


def test_only_books_written_before_their_open_count():
    log = """book 2026-12-21: replay 2026-12-18, 13 columns, 7068 tickers
book 2026-12-21: 15 legs built
=== Mon Dec 21 14:42:52 PST 2026 eod leads done ===
=== Tue Dec 22 13:15:05 PST 2026 eod start ===
book 2026-12-22: replay 2026-12-18, 13 columns, 7068 tickers
=== Wed Dec 23 07:10:00 PST 2026 nightly done ===
"""
    w = L.times(None, "2026-12-23", "2026-12-23T23:00:00+00:00", True, log)
    assert w["basis"].tolist() == ["job log", "job log", "written"] and w["recorded_at"].iloc[0] == "2026-12-21T22:42:52+00:00"
    t = pd.DataFrame({"as_of": ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]})
    assert L.in_time(t, w).tolist() == [False, True, False, True]           # unknown, in time, after the open, in time
    assert L.in_time(t, None).tolist() == [False] * 4
    again = L.times(w, "2026-12-23", "2026-12-24T14:00:00+00:00", True, "")
    assert len(again) == 3 and again["recorded_at"].iloc[-1] == "2026-12-24T14:00:00+00:00"
    assert L.times(w, "2026-12-24", "x", False, "").equals(w)                # nothing was built: no time


def test_empty_record():
    assert L.summary(pd.DataFrame())["days"] == 0


def test_candidates_reads_replay_selection():
    sel = pd.DataFrame({"signal": ["a", "a", "b", "c"], "column": ["ca", "ca", "cb", "cc"],
                        "orientation": [1, 1, -1, 1], "family": ["f", "f", "g", "h"],
                        "universe": ["all stocks"] * 3 + ["large caps ($2B+)"],
                        "leg": ["both", "long", "both", "both"]})
    c = L.candidates(sel, ["b", "a"], "all stocks")
    assert [x.name for x in c] == ["b", "a"] and c[0].orientation == -1
