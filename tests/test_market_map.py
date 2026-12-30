"""Market map — SPY return attribution by sector and stock, and ETF returns."""
import numpy as np
import pandas as pd
import pytest

from barstore import market_map as mm


def _closes(rows: dict[str, list[float]], start="2026-01-02") -> pd.DataFrame:
    n = len(next(iter(rows.values())))
    idx = pd.bdate_range(start, periods=n).strftime("%Y-%m-%d")
    return pd.DataFrame(rows, index=idx)


# ---- holdings ---------------------------------------------------------------

def test_resolve_holdings_applies_aliases_and_reports_coverage():
    h = pd.DataFrame({
        "ticker": ["AAA", "MMC", "ZZZ"],
        "sector": ["Technology", "Financial Services", "Energy"],
        "weight": [0.6, 0.3, 0.1],
    })
    out, covered = mm.resolve_holdings(h, aliases={"MMC": "MRSH"},
                                       available={"AAA", "MRSH"})
    assert list(out["ticker"]) == ["AAA", "MRSH"]       # alias applied, ZZZ dropped
    assert covered == pytest.approx(0.9)                 # share of index weight we can price


def test_resolve_holdings_merges_duplicate_tickers_after_alias():
    h = pd.DataFrame({"ticker": ["BK", "BNY"], "sector": ["Financial Services"] * 2,
                      "weight": [0.2, 0.1]})
    out, _ = mm.resolve_holdings(h, aliases={"BK": "BNY"}, available={"BNY"})
    assert len(out) == 1 and out["weight"].iloc[0] == pytest.approx(0.3)


# ---- drifted weights ----------------------------------------------------------

def test_drifted_weights_follow_relative_price_moves():
    closes = _closes({"A": [100, 200, 200], "B": [100, 100, 100]})
    base = pd.Series({"A": 0.5, "B": 0.5})
    w = mm.drifted_weights(base, closes, anchor=closes.index[0])
    assert w.iloc[0].tolist() == pytest.approx([0.5, 0.5])
    assert w.iloc[1].tolist() == pytest.approx([2 / 3, 1 / 3])   # A doubled
    assert w.sum(axis=1).tolist() == pytest.approx([1.0, 1.0, 1.0])


def test_drifted_weights_anchor_in_the_middle_reconstructs_the_past():
    # weights are known at the anchor (last day); earlier days are backed out
    closes = _closes({"A": [50, 100], "B": [100, 100]})
    base = pd.Series({"A": 0.5, "B": 0.5})
    w = mm.drifted_weights(base, closes, anchor=closes.index[-1])
    assert w.iloc[0].tolist() == pytest.approx([1 / 3, 2 / 3])


def test_drifted_weights_zero_where_price_missing():
    closes = _closes({"A": [np.nan, 100, 100], "B": [100, 100, 100]})
    w = mm.drifted_weights(pd.Series({"A": 0.5, "B": 0.5}), closes, anchor=closes.index[-1])
    assert w.iloc[0].tolist() == pytest.approx([0.0, 1.0])       # A not trading yet


# ---- attribution -----------------------------------------------------------------

def test_contributions_sum_to_the_cap_weighted_index_return():
    rng = np.random.default_rng(3)
    px = 100 * np.cumprod(1 + rng.normal(0, 0.02, size=(30, 4)), axis=0)
    closes = _closes({t: px[:, i] for i, t in enumerate("ABCD")})
    base = pd.Series({"A": 0.4, "B": 0.3, "C": 0.2, "D": 0.1})
    sectors = pd.Series({"A": "Technology", "B": "Technology", "C": "Energy", "D": "Utilities"})
    res = mm.attribute(closes, base, sectors, anchor=closes.index[10])

    # an index holding these weights, rebalanced never, returns sum(w_prev * r)
    shares = base / closes.loc[closes.index[10]]
    value = (closes * shares).sum(axis=1)
    true_ret = value.pct_change().dropna()
    assert res.index_ret.values == pytest.approx(true_ret.values)
    assert res.by_sector.sum(axis=1).values == pytest.approx(true_ret.values)
    assert set(res.by_sector.columns) == {"Technology", "Energy", "Utilities"}
    assert res.by_stock.sum(axis=1).values == pytest.approx(true_ret.values)


def test_attribute_uses_prior_day_weight():
    # A doubles on day 2: its contribution that day uses day-1 weight (0.5), not day-2
    closes = _closes({"A": [100, 200], "B": [100, 100]})
    res = mm.attribute(closes, pd.Series({"A": 0.5, "B": 0.5}),
                       pd.Series({"A": "Technology", "B": "Energy"}), anchor=closes.index[0])
    assert res.by_stock.iloc[0].to_dict() == pytest.approx({"A": 0.5, "B": 0.0})


def test_attribute_treats_missing_return_as_zero_contribution():
    closes = _closes({"A": [100, np.nan, 110], "B": [100, 101, 102]})
    res = mm.attribute(closes, pd.Series({"A": 0.5, "B": 0.5}),
                       pd.Series({"A": "Technology", "B": "Energy"}), anchor=closes.index[0])
    assert np.isfinite(res.by_stock.values).all()


def test_attribute_with_snapshots_uses_latest_snapshot_on_or_before_each_date():
    closes = _closes({"A": [100, 110, 121, 133.1], "B": [100, 100, 100, 100]})
    d = closes.index
    sectors = pd.Series({"A": "Technology", "B": "Energy"})
    snaps = {
        d[0]: (pd.Series({"A": 0.5, "B": 0.5}), sectors),
        d[2]: (pd.Series({"A": 0.9, "B": 0.1}), sectors),
    }
    res = mm.attribute_with_snapshots(closes, snaps)
    # day d[1] uses the first snapshot's drifted weights; d[3] the second's
    assert res.by_stock.loc[d[1], "A"] == pytest.approx(0.5 * 0.10)
    assert res.by_stock.loc[d[3], "A"] == pytest.approx(0.9 * 0.10)
    assert list(res.index_ret.index) == list(d[1:])


def test_attribute_with_snapshots_falls_back_to_earliest_for_older_dates():
    closes = _closes({"A": [100, 110, 121], "B": [100, 100, 100]})
    sectors = pd.Series({"A": "Technology", "B": "Energy"})
    res = mm.attribute_with_snapshots(
        closes, {closes.index[-1]: (pd.Series({"A": 0.5, "B": 0.5}), sectors)})
    assert len(res.index_ret) == 2 and np.isfinite(res.index_ret.values).all()


# ---- ETF returns -------------------------------------------------------------

def test_daily_returns_drop_first_row():
    closes = _closes({"SPY": [100, 101, 99.99]})
    r = mm.daily_returns(closes)
    assert r["SPY"].tolist() == pytest.approx([0.01, -0.01])


def test_attribution_exposes_prior_day_weights_and_returns():
    closes = _closes({"A": [100, 200, 220], "B": [100, 100, 100]})
    res = mm.attribute(closes, pd.Series({"A": 0.5, "B": 0.5}),
                       pd.Series({"A": "Technology", "B": "Energy"}), anchor=closes.index[0])
    d2 = closes.index[2]
    assert res.weights.loc[d2, "A"] == pytest.approx(2 / 3)
    assert res.returns.loc[d2, "A"] == pytest.approx(0.10)
    assert res.by_stock.loc[d2, "A"] == pytest.approx(2 / 3 * 0.10)


def _split_case(break_day, ex="d5", v=2.0):
    """A flat stock at 100 whose stored prices halve on `break_day` (None: already adjusted), after a 2-for-1 recorded on `ex`."""
    days = [f"d{i}" for i in range(9)]
    raw = pd.Series([100.0 if break_day and d < break_day else 50.0 for d in days], index=days)
    adj = raw.where(raw.index >= ex, raw / v).to_frame("X")
    return adj, pd.DataFrame({"X": 1000.0}, index=days), pd.DataFrame({"ticker": ["X"], "ex_date": [ex], "type": ["split"], "value": [v]})


def test_clean_closes_undoes_a_split_the_prices_already_include():
    adj, vol, sp = _split_case(None)
    assert adj["X"].iloc[0] == 25.0
    assert mm.clean_closes(adj, adj, vol, sp)["X"].tolist() == [50.0] * 9


def test_clean_closes_leaves_a_real_split_and_one_recorded_a_day_late():
    for day in ("d5", "d4"):
        adj, vol, sp = _split_case(day)
        assert mm.clean_closes(adj, adj, vol, sp)["X"].tolist() == adj["X"].tolist()


def test_clean_closes_keeps_a_real_gap_on_the_day_of_a_real_split():
    """MOVE, April 7, 2026: 1.358 for 1, opened at 9.09 after 10.34, closed at 12.13."""
    days = [f"d{i}" for i in range(9)]
    v = 1.358
    c = pd.DataFrame({"X": [11.5 / v] * 4 + [10.34 / v, 12.13, 11.05, 11.51, 10.9]}, index=days)
    o = c.copy(); o.loc["d5", "X"] = 9.09
    sp = pd.DataFrame({"ticker": ["X"], "ex_date": ["d5"], "type": ["split"], "value": [v]})
    assert mm.clean_closes(o, c, c * 0 + 1000, sp)["X"].tolist() == c["X"].tolist()


def test_clean_closes_drops_prices_before_the_first_trade_and_bridges_a_short_halt():
    days = [f"d{i}" for i in range(5)]
    c = pd.DataFrame({"X": [90.0, 90.0, 10.0, np.nan, 11.0]}, index=days)
    vol = pd.DataFrame({"X": [0.0, 0.0, 5.0, np.nan, 5.0]}, index=days)
    out = mm.clean_closes(c, c, vol, pd.DataFrame({"ticker": [], "ex_date": [], "type": [], "value": []}))["X"]
    assert out.isna().tolist() == [True, True, False, False, False] and out["d3"] == 10.0
