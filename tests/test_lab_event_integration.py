import numpy as np
import pandas as pd

import run_signal_lab
from barstore.events.tables import TABLES, EventStore
from barstore.lab.catalog import EVENT_SIGNAL_NAMES, default_registry, full_registry
from barstore.lab.event_signals import EVENT_COLUMNS, load_event_tables
from barstore.lab.panel import build_lab_panel, load_adjusted_bars
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


def test_full_registry_adds_twelve_event_signals():
    base, full = default_registry(), full_registry()
    assert len(full) == len(base) + 12 == len(base) + len(EVENT_SIGNAL_NAMES)
    fams = {full.get(n).family for n in EVENT_SIGNAL_NAMES}
    assert fams == {"earnings", "insider", "sentiment"}
    assert set(EVENT_COLUMNS) <= set(full.columns())
    assert full.get("fresh_report").orientation == -1
    assert full.get("insider_net_buying").column == "insider_net_buy_90"


def _demo_with_events(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=3, years=3)
    store = BarStore(d)
    dates = sorted(store._read_table("bars")["date"].unique())
    rng = np.random.default_rng(0)
    earn = [[t, dates[i], dates[i], "before", float(rng.normal()), 0.5]
            for t in DEMO_TICKERS for i in range(70, len(dates), 63)]
    ins = [[t, dates[i], dates[i], str(k), "x", "Officer", "P", 100.0, 10.0]
           for k, t in enumerate(DEMO_TICKERS[:3]) for i in range(80, len(dates), 40)]
    es = EventStore(d)
    es.upsert("earnings", pd.DataFrame(earn, columns=TABLES["earnings"][0]))
    es.upsert("insider", pd.DataFrame(ins, columns=TABLES["insider"][0]))
    es.mark_covered("insider", DEMO_TICKERS)
    return d, store, dates


def test_build_lab_panel_carries_event_columns(tmp_path):
    d, store, dates = _demo_with_events(tmp_path)
    end = dates[-1]
    bars = load_adjusted_bars(store, DEMO_TICKERS, "0000-01-01", end)
    bench = store.benchmark("0000-01-01", end, as_of=end)
    panel = build_lab_panel(bars, bench, full_registry().columns(), min_price=1.0,
                            min_dollar_volume=0.0, events=load_event_tables(d))
    assert panel["eps_surprise"].notna().any()
    assert (panel["insider_buyers_90"] > 0).any()
    assert panel["news_tone_7d"].isna().all()          # no sentiment table


def test_run_scores_event_signals_when_tables_exist(tmp_path):
    d, _, _ = _demo_with_events(tmp_path)
    out = run_signal_lab.run(d, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None)
    res = out["results"]
    assert len(res) == len(full_registry()) * 12
    assert {"earnings_surprise", "insider_net_buying"} <= set(res["signal"])
