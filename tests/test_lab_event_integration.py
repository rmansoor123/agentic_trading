import numpy as np
import pandas as pd

import run_signal_lab
from barstore.events.tables import TABLES, EventStore
from barstore.lab.catalog import EVENT_SIGNAL_NAMES, default_registry, full_registry
from barstore.lab.event_signals import EVENT_COLUMNS, load_event_tables
from barstore.lab.panel import build_lab_panel, load_adjusted_bars
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


def test_full_registry_adds_fourteen_event_signals():
    base, full = default_registry(), full_registry()
    assert len(full) == len(base) + 14 == len(base) + len(EVENT_SIGNAL_NAMES)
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
    EventStore(d).mark_complete("earnings")
    EventStore(d).mark_complete("insider")
    out = run_signal_lab.run(d, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None)
    res = out["results"]
    assert len(res) == len(full_registry(families={"earnings", "insider"})) * 12
    assert {"earnings_surprise", "insider_net_buying"} <= set(res["signal"])


def test_full_registry_can_be_limited_to_families():
    base = default_registry()
    earn = full_registry(families={"earnings"})
    assert len(earn) == len(base) + 7
    assert {"earnings_surprise", "earnings_surprise_vs_price", "earnings_reaction",
            "late_in_quarter", "fresh_report"} <= {s.name for s in earn.all()}
    assert len(full_registry(families=set())) == len(base)
    assert len(full_registry()) == len(base) + 14


def test_run_skips_families_whose_backfill_is_incomplete(tmp_path):
    d, _, _ = _demo_with_events(tmp_path)
    es = EventStore(d)
    es.mark_complete("earnings")                # insider covered but backfill unfinished
    msgs = []
    out = run_signal_lab.run(d, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=msgs.append)
    sigs = set(out["results"]["signal"])
    assert "earnings_surprise" in sigs and "fresh_report" in sigs
    insider_or_sentiment = {n for n in EVENT_SIGNAL_NAMES
                            if full_registry().get(n).family in ("insider", "sentiment")}
    assert not sigs & insider_or_sentiment
    assert len(out["results"]) == len(full_registry(families={"earnings"})) * 12
    text = "\n".join(map(str, msgs))
    assert "backfill incomplete" in text and "insider" in text


def test_run_with_no_complete_table_scores_price_signals_only(tmp_path):
    d, _, _ = _demo_with_events(tmp_path)
    out = run_signal_lab.run(d, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None)
    assert len(out["results"]) == len(default_registry()) * 12


def test_events_after_a_date_do_not_change_event_columns_up_to_it(tmp_path):
    """Point-in-time invariance through build_lab_panel (spec section 1)."""
    d, store, dates = _demo_with_events(tmp_path)
    es = EventStore(d)
    sent = [[t, dates[i], 3, 0.2] for t in DEMO_TICKERS for i in range(0, len(dates), 3)]
    es.upsert("sentiment", pd.DataFrame(sent, columns=TABLES["sentiment"][0]))
    es.mark_covered("sentiment", DEMO_TICKERS)
    end = dates[-1]
    bars = load_adjusted_bars(store, DEMO_TICKERS, "0000-01-01", end)
    bench = store.benchmark("0000-01-01", end, as_of=end)
    cols = full_registry().columns()

    def build():
        return build_lab_panel(bars, bench, cols, min_price=1.0, min_dollar_volume=0.0,
                               events=load_event_tables(d))

    before = build()
    k = len(dates) - 120
    T, nxt = dates[k], dates[k + 1]
    later = dates[k + 1:k + 60:7]
    es.upsert("earnings", pd.DataFrame(
        [[t, T, T, "after", 2.0, 0.5] for t in DEMO_TICKERS]           # after the close of T
        + [[t, x, x, "before", -1.0, 0.5] for t in DEMO_TICKERS for x in later],
        columns=TABLES["earnings"][0]))
    es.upsert("insider", pd.DataFrame(
        [[t, dates[k - 3], nxt, "99", "late filer", "Director", "P", 5000.0, 20.0]
         for t in DEMO_TICKERS]                                       # traded before T, filed T+1
        + [[t, x, x, "98", "y", "Officer", "S", 1000.0, 20.0] for t in DEMO_TICKERS
           for x in later], columns=TABLES["insider"][0]))
    es.upsert("sentiment", pd.DataFrame([[t, x, 50, -0.9] for t in DEMO_TICKERS for x in later],
                                        columns=TABLES["sentiment"][0]))
    after = build()

    ev_cols = list(EVENT_COLUMNS)
    a = before[before["date"] <= T].sort_values(["ticker", "date"]).reset_index(drop=True)
    b = after[after["date"] <= T].sort_values(["ticker", "date"]).reset_index(drop=True)
    assert len(a) and a[["ticker", "date"]].equals(b[["ticker", "date"]])
    pd.testing.assert_frame_equal(a[ev_cols], b[ev_cols])
    # the new events do show up after T
    a2 = before[before["date"] == later[1]].set_index("ticker")
    b2 = after[after["date"] == later[1]].set_index("ticker")
    assert not a2["insider_buyers_90"].equals(b2["insider_buyers_90"])
