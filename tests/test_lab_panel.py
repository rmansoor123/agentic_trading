import numpy as np
import pandas as pd
import pytest

from barstore.lab.catalog import default_registry
from barstore.lab.panel import (build_lab_panel, load_adjusted_bars, market_regime,
                                prepare_returns)
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("lab"))
    generate_demo_store(d, seed=11, years=3)
    store = BarStore(d)
    end = store.store_meta()["history_range"].split("..")[1]
    bars = load_adjusted_bars(store, DEMO_TICKERS, "0000-01-01", end)
    bench = store.benchmark("0000-01-01", end, as_of=end)
    return bars, bench


def test_load_adjusted_bars_shape_and_session_filter(demo):
    bars, _ = demo
    assert list(bars.columns) == ["ticker", "date", "open", "high", "low", "close", "volume"]
    assert set(bars["ticker"]) == set(DEMO_TICKERS)


def test_market_regime_marks_trailing_63_day_direction():
    dates = pd.bdate_range("2024-01-01", periods=130).strftime("%Y-%m-%d")
    close = np.r_[np.linspace(100, 120, 65), np.linspace(120, 90, 65)]
    reg = market_regime(pd.DataFrame({"date": dates, "close": close}))
    assert reg.loc[dates[64]] == "up" and reg.loc[dates[129]] == "down"
    assert dates[10] not in reg.index


def test_prepare_returns_winsorises_and_takes_the_universe_mean():
    fa = np.r_[np.linspace(0, 0.1, 200), 5.0]
    fb = np.linspace(-0.3, 0.05, 150) ** 3
    p = pd.DataFrame({
        "date": ["2024-01-02"] * len(fa) + ["2024-01-03"] * len(fb),
        "ticker": [f"T{i}" for i in range(len(fa) + len(fb))],
        "fwd_1d": np.r_[fa, fb]})
    out = prepare_returns(p, horizons=(1,))
    a = out[out["date"] == "2024-01-02"]
    b = out[out["date"] == "2024-01-03"]
    # outlier clipped to the date's 99th percentile
    assert a["w_fwd_1"].max() == pytest.approx(np.quantile(fa, 0.99), rel=1e-5)
    assert a["w_fwd_1"].min() == pytest.approx(np.quantile(fa, 0.01), abs=1e-6)
    assert b["w_fwd_1"].max() == pytest.approx(np.quantile(fb, 0.99), rel=1e-5)
    assert b["w_fwd_1"].min() == pytest.approx(np.quantile(fb, 0.01), rel=1e-5)
    # mkt_1 is the per-date mean of that date's winsorised values
    ma, mb = a["mkt_1"].iloc[0], b["mkt_1"].iloc[0]
    assert (a["mkt_1"] == ma).all() and (b["mkt_1"] == mb).all()
    assert ma == pytest.approx(a["w_fwd_1"].astype("float64").mean(), rel=1e-5)
    assert mb == pytest.approx(b["w_fwd_1"].astype("float64").mean(), rel=1e-5)
    assert ma != pytest.approx(mb, rel=1e-3)
    assert ma != pytest.approx(fa.mean(), rel=1e-3)  # not the raw mean


def test_build_lab_panel_has_every_catalog_column_and_universe_rows_only(demo):
    bars, bench = demo
    cols = default_registry().columns()
    panel = build_lab_panel(bars, bench, cols, horizons=(1, 5), min_price=1.0,
                            min_dollar_volume=0.0, chunk=4)
    missing = [c for c in cols if c not in panel.columns]
    assert missing == []
    assert {"regime", "fwd_1d", "w_fwd_1", "mkt_1", "fwd_5d"} <= set(panel.columns)
    assert panel["regime"].dropna().isin(["up", "down"]).all()
    # forward return enters at the next open
    t = panel[panel["ticker"] == DEMO_TICKERS[0]].sort_values("date").reset_index(drop=True)
    b = bars[bars["ticker"] == DEMO_TICKERS[0]].set_index("date")
    d = t["date"].iloc[300]
    dates = list(b.index)
    i = dates.index(d)
    expected = b["close"].iloc[i + 1] / b["open"].iloc[i + 1] - 1
    assert t["fwd_1d"].iloc[300] == pytest.approx(expected, rel=1e-5)


def test_build_lab_panel_applies_the_universe_gate(demo):
    bars, bench = demo
    panel = build_lab_panel(bars, bench, ["atr_pct"], horizons=(1,), min_price=1e9,
                            min_dollar_volume=0.0)
    assert panel.empty
