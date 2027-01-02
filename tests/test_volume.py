"""Price times volume must be the dollars of that day, also before a split (found wrong on 2027-01-02)."""
import numpy as np
import pandas as pd

from barstore.lab import fast_bars, volume as V

DAYS = [str(d.date()) for d in pd.bdate_range("2026-07-01", "2026-10-30")]


def store(tmp_path, old, new):
    """Two stocks with the same dollars every day; each splits ten for one, UP inside the fetched history, LATE after it. Stored as the vendor sends it."""
    rows = []
    for t, ex, basis in (("UP", old, 10.0), ("LATE", new, 1.0), ("DOWN", old, 0.1)):
        k = 0.1 if t == "DOWN" else 10.0
        for d in DAYS:
            before = d < ex
            rows.append((t, d, *[100.0 * k if before else 100.0] * 4, 1000.0 * (basis / k if before else 1.0)))
    pd.DataFrame(rows, columns=["ticker", "date", "open", "high", "low", "close", "volume"]).to_parquet(tmp_path / "bars.parquet")
    pd.DataFrame([("UP", old, "split", 10.0), ("LATE", new, "split", 10.0), ("DOWN", old, "split", 0.1)], columns=["ticker", "ex_date", "type", "value"]).to_parquet(tmp_path / "corporate_actions.parquet")


def test_dollars_are_the_same_before_and_after_a_split(tmp_path):
    store(tmp_path, "2026-08-03", "2026-10-01")
    for end in (DAYS[-1], "2026-08-31"):
        w = fast_bars.tables(str(tmp_path), ["UP", "LATE", "DOWN"], DAYS[0], end, [d for d in DAYS if d <= end])
        assert np.allclose(w["raw_close"] * w["volume"], 100_000)
        assert np.allclose(w["volume_even"], w["volume_even"].iloc[0])
    assert w["ahead"]["UP"].iloc[0] == 10 and w["ahead"]["UP"].iloc[-1] == 1 and w["ahead"]["LATE"].iloc[-1] == 10 and w["ahead"]["DOWN"].iloc[0] == .1


def test_only_splits_inside_the_fetched_history_are_taken_out():
    d = np.array(["2026-08-01", "2026-09-01", "2026-09-30"], object)
    assert V.as_traded(d, [10, 10, 10], [("2026-08-05", 10.0), ("2026-09-15", 2.0)]).tolist() == [1, 10, 10]


def test_a_split_is_no_rush_of_buyers():
    from barstore.flow import pressure as F
    n, late = 120, np.arange(120) >= 100
    c = pd.Series(100 + np.arange(n) % 2 * 1.0)
    b = pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "split_close": c, "raw_close": c * np.where(late, 1, 10), "volume": np.where(late, 1000.0, 100.0)})
    out = F.price_metrics(b)
    assert out["acc_dist_20"].dropna().eq(0).all()                                                  # the same trading every day
    assert np.allclose(out["avg_volume_20"].iloc[[90, 119]], [100, 1000])


def test_the_panel_compares_days_in_one_kind_of_share():
    from barstore import calibration as CA
    n = 300
    late, c = np.arange(n) >= 250, 100 + np.sin(np.arange(n))
    b = pd.DataFrame({"ticker": "A", "date": [str(d.date()) for d in pd.bdate_range("2025-01-01", periods=n)], "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": np.where(late, 1000.0, 100.0), "raw_close": c * np.where(late, 1, 10), "split_close": c})
    spy = b[["date", "close"]].assign(ticker="SPY")
    same = b.assign(volume=1000.0, raw_close=c)
    x, y = (CA.add_professional(CA.build_panel(k), spy) for k in (b, same))
    for k in ("volume_dryup", "money_flow_index", "chaikin_money_flow", "up_down_volume_ratio", "amihud"):
        assert np.allclose(x[k], y[k], equal_nan=True), k
