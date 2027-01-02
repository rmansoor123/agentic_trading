import numpy as np
import pandas as pd
import pytest

from barstore.lab.catalog import default_registry
from barstore.lab.panel import (benchmark_forward_returns, build_lab_panel, gate_inputs,
                                load_benchmark, load_adjusted_bars,
                                market_regime, prepare_returns)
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
    raw = store.history("NVDA", "0000-01-01", end, as_of=end, adjusted=False)
    split = store.corporate_actions("NVDA", end)["ex_date"].iloc[0]
    raw["volume"] = raw["volume"] / np.where(raw["date"] < split, 2, 1)        # the vendor's volume already carries the split; as traded it was half (lab/volume.py)
    return bars, bench, raw, split


def test_load_adjusted_bars_shape_and_session_filter(demo):
    bars = demo[0]
    assert list(bars.columns) == ["ticker", "date", "open", "high", "low", "close", "volume",
                                  "raw_close", "split_close"]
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
    bars, bench = demo[:2]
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
    bars, bench = demo[:2]
    panel = build_lab_panel(bars, bench, ["atr_pct"], horizons=(1,), min_price=1e9,
                            min_dollar_volume=0.0)
    assert panel.empty


def test_raw_close_is_carried_alongside_adjusted_prices(demo):
    bars, _, raw, split = demo
    nv = bars[bars["ticker"] == "NVDA"].set_index("date")
    r = raw.set_index("date")
    pre = nv.index < split
    # adjusted close knows the later 2:1 split; raw_close is what traded that day
    assert nv.loc[pre, "close"].to_numpy() == pytest.approx(0.5 * r.loc[pre, "close"].to_numpy())
    assert nv["raw_close"].to_numpy() == pytest.approx(r["close"].to_numpy())


def test_gate_uses_raw_price_and_raw_dollar_volume_before_a_split(demo):
    bars, _, raw, split = demo
    nv = bars[bars["ticker"] == "NVDA"].sort_values("date").reset_index(drop=True)
    price, dv20 = gate_inputs(nv)
    r = raw.sort_values("date").reset_index(drop=True)
    raw_dv20 = (r["close"] * r["volume"]).rolling(20, min_periods=15).mean()
    pre = (nv["date"] < split).to_numpy()
    assert price[pre].to_numpy() == pytest.approx(r.loc[pre, "close"].to_numpy())
    assert dv20[pre].dropna().to_numpy() == pytest.approx(raw_dv20[pre].dropna().to_numpy())
    adj_dv20 = (nv["close"] * nv["volume"]).rolling(20, min_periods=15).mean()
    assert not np.allclose(dv20[pre].dropna(), adj_dv20[pre].dropna())


def test_build_lab_panel_gates_on_raw_price_and_logs_raw_dollar_volume(demo):
    bars, bench, raw, split = demo
    r = raw.set_index("date")
    pre_raw = r.loc[r.index < split, "close"]
    cut = float(pre_raw.median())      # adjusted pre-split prices are all half of raw
    panel = build_lab_panel(bars, bench, ["log_dollar_volume"], horizons=(1,),
                            min_price=cut, min_dollar_volume=0.0)
    nv = panel[panel["ticker"] == "NVDA"].set_index("date")
    kept_pre = nv.index[nv.index < split]
    assert len(kept_pre) > 0
    assert (r.loc[kept_pre, "close"] >= cut).all()
    assert (0.5 * r.loc[kept_pre, "close"] < cut).any()   # an adjusted gate would drop these
    raw_dv20 = (r["close"] * r["volume"]).rolling(20, min_periods=15).mean()
    d = kept_pre[-1]
    assert nv.loc[d, "log_dollar_volume"] == pytest.approx(np.log(raw_dv20.loc[d]), rel=1e-5)


def test_benchmark_forward_returns_enter_next_open_exit_h_closes_later():
    dates = pd.bdate_range("2024-01-01", periods=6).strftime("%Y-%m-%d")
    bench = pd.DataFrame({"date": dates, "open": [10, 11, 12, 13, 14, 15.0],
                          "close": [10.5, 11.5, 12.5, 13.5, 14.5, 15.5]})
    f = benchmark_forward_returns(bench, (1, 3))
    assert f.loc[dates[0], 1] == pytest.approx(11.5 / 11 - 1)
    assert f.loc[dates[0], 3] == pytest.approx(13.5 / 11 - 1)
    assert np.isnan(f.loc[dates[3], 3]) and np.isnan(f.loc[dates[5], 1])


def test_load_benchmark_keeps_trading_sessions_only(tmp_path):
    generate_demo_store(str(tmp_path), seed=11, years=1)
    store = BarStore(str(tmp_path))
    end = store.store_meta()["history_range"].split("..")[1]
    full = store.benchmark("0000-01-01", end, as_of=end)
    days = set(full["date"].iloc[::2])                    # pretend every other day closed
    b = load_benchmark(store, "0000-01-01", end, sessions=days)
    assert set(b["date"]) == days
    assert len(load_benchmark(store, "0000-01-01", end)) == len(full)


def test_keep_from_matches_trimming_the_full_panel(demo):
    bars, bench = demo[:2]
    cols = ["ret_1d", "log_dollar_volume"]
    full = build_lab_panel(bars, bench, cols, horizons=(1, 5), min_price=1.0,
                           min_dollar_volume=0.0)
    cut = sorted(full["date"].unique())[200]
    trimmed = full[full["date"] >= cut].reset_index(drop=True)
    kept = build_lab_panel(bars, bench, cols, horizons=(1, 5), min_price=1.0,
                           min_dollar_volume=0.0, keep_from=cut)
    pd.testing.assert_frame_equal(kept, trimmed[kept.columns])
