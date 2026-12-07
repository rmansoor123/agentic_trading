import numpy as np
import pandas as pd
import pytest

from barstore.lab.panel import build_lab_panel, load_adjusted_bars
from barstore.lab.universes import UNIVERSES, market_cap_series, universe
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("lab_universe"))
    generate_demo_store(d, seed=11, years=3)
    store = BarStore(d)
    end = store.store_meta()["history_range"].split("..")[1]
    bars = load_adjusted_bars(store, DEMO_TICKERS, "0000-01-01", end)
    bench = store.benchmark("0000-01-01", end, as_of=end)
    raw = store.history("NVDA", "0000-01-01", end, as_of=end, adjusted=False)
    split = store.corporate_actions("NVDA", end)["ex_date"].iloc[0]
    return bars, bench, raw, split


def test_universes_are_named_and_large_is_two_billion():
    assert universe("all").min_market_cap == 0.0
    large = universe("large")
    assert large.min_market_cap == 2e9
    assert (large.lab_subdir, large.leads_stem, large.source) == \
        ("lab_large", "lab_leads_large", "lab_large")
    assert (UNIVERSES["all"].lab_subdir, UNIVERSES["all"].leads_stem,
            UNIVERSES["all"].source) == ("lab", "lab_leads", "lab")
    with pytest.raises(KeyError):
        universe("mid")


def test_split_close_is_on_todays_split_basis_without_dividends(demo):
    bars, _, raw, split = demo
    nv = bars[bars["ticker"] == "NVDA"].set_index("date")
    r = raw.set_index("date")
    pre, post = nv.index < split, nv.index >= split
    assert nv.loc[pre, "split_close"].to_numpy() == \
        pytest.approx(0.5 * r.loc[pre, "close"].to_numpy())
    assert nv.loc[post, "split_close"].to_numpy() == pytest.approx(r.loc[post, "close"].to_numpy())


def test_market_cap_series_is_split_close_times_current_shares():
    p = pd.DataFrame({"ticker": ["A", "A", "B", "C"], "split_close": [10.0, 20.0, 5.0, 7.0]})
    cap = market_cap_series(p, {"A": 1e8, "B": 2e9})
    assert cap.tolist()[:3] == [1e9, 2e9, 1e10]
    assert np.isnan(cap.iloc[3])            # unknown share count: never in a cap-gated universe


def test_build_lab_panel_gates_on_point_in_time_market_cap(demo):
    bars, bench, raw, split = demo
    nv = bars[bars["ticker"] == "NVDA"].set_index("date")
    shares = {t: 1e8 for t in DEMO_TICKERS}
    cut = float(nv["split_close"].median()) * 1e8
    panel = build_lab_panel(bars, bench, ["atr_pct"], horizons=(1,), min_price=1.0,
                            min_dollar_volume=0.0, min_market_cap=cut, shares=shares)
    kept = panel[panel["ticker"] == "NVDA"]["date"]
    assert len(kept) > 0
    assert (nv.loc[kept, "split_close"] * 1e8 >= cut).all()
    everything = build_lab_panel(bars, bench, ["atr_pct"], horizons=(1,), min_price=1.0,
                                 min_dollar_volume=0.0)
    assert len(everything[everything["ticker"] == "NVDA"]) > len(kept)


def test_market_cap_gate_requires_share_counts(demo):
    bars, bench = demo[:2]
    with pytest.raises(ValueError):
        build_lab_panel(bars, bench, ["atr_pct"], horizons=(1,), min_market_cap=2e9)
