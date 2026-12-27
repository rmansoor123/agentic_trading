import numpy as np
import pandas as pd
import pytest
from barstore.adjust.engine import adjust_bars
from barstore.lab import fast_bars as F


def test_same_numbers_as_the_adjustment_engine(tmp_path):
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-01-01", periods=12)]
    rng = np.random.default_rng(1)
    rows = [{"ticker": t, "date": d, **{k: 50 + rng.random() for k in F.FIELDS}, "volume": 100.0} for t in ("A", "B") for d in days if not (t == "B" and d == days[4])]
    bars = pd.DataFrame(rows)
    acts = pd.DataFrame([("A", days[0], "split", 3.0), ("A", days[5], "dividend", 1.5), ("A", days[5], "split", 2.0), ("B", days[4], "dividend", 2.0), ("B", "2027-01-01", "split", 9.0)],
                        columns=["ticker", "ex_date", "type", "value"])
    bars.sample(frac=1, random_state=1).to_parquet(tmp_path / "bars.parquet")
    acts.to_parquet(tmp_path / "corporate_actions.parquet")
    w = F.tables(str(tmp_path), ["A", "B"], days[0], days[-1], days)
    for t in ("A", "B"):
        want = adjust_bars(bars[bars["ticker"] == t], acts[acts["ticker"] == t], days[-1]).set_index("date")
        for k in F.FIELDS:
            pd.testing.assert_series_equal(w[k][t].dropna(), want[k], check_names=False)
    assert np.isnan(w["close"].loc[days[4], "B"])


def test_a_huge_dividend_counts_only_if_the_price_shows_it():
    from barstore.lab.fast_bars import factors
    days, act = np.array(["2024-01-02", "2024-01-03"], dtype=object), [("2024-01-03", "dividend", 8.0)]
    assert factors(days, np.array([20.0, 12.1]), act, check=True)[0] == pytest.approx(0.6)
    assert factors(days, np.array([20.0, 19.9]), act, check=True)[0] == 1.0
    assert factors(days, np.array([20.0, 19.9]), [("2024-01-03", "dividend", 1168.0)], check=True)[0] == 1.0
    assert factors(days, np.array([20.0, 19.9]), act)[0] == pytest.approx(0.6)          # finished studies repeat as they were
