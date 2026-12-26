# scripts/precompute_lab_leads.py
"""Nightly: long and short leads per bucket from the lab's validated signals.

Reads data/lab/results.parquet (the weekly lab run), computes TODAY's value of every live
signal with the lab's own panel builder on the last ~320 sessions (the same code the lab
tested — no second implementation), scores and constructs leads (barstore.lab.lab_leads)
and writes data/lab_leads.parquet. No API calls.

Each universe (barstore.lab.universes) gets its own leads from its own lab results:
"all" from data/lab/ -> data/lab_leads.parquet, "large" ($2B+ today) from data/lab_large/
-> data/lab_leads_large.parquet. Today's panel is built once and shared.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_lab_leads.py [--universe all|large]
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore import sessions                                      # noqa: E402
from barstore.events.tables import EventStore                     # noqa: E402
from barstore.lab.catalog import TABLE_FAMILY, full_registry      # noqa: E402
from barstore.lab.event_signals import EVENT_COLUMNS, load_event_tables  # noqa: E402
from barstore.lab.lab_leads import LAB_LEAD_COLUMNS, _bands, build_lab_leads, trade_levels  # noqa: E402
from barstore.lab.leader_signals import load_leader_context        # noqa: E402
from barstore.lab.legs import signal_ranks                         # noqa: E402
from barstore.lab.live import lab_version, latest_run_date, live_signals  # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars, load_benchmark  # noqa: E402
from barstore.lab.universes import UNIVERSES, Universe, universe  # noqa: E402
from barstore import focus, practice                                      # noqa: E402
from barstore.leads import RiskBudget                              # noqa: E402
from barstore.store.barstore import BarStore                       # noqa: E402

RESULT_COLUMNS = ["signal", "family", "column", "orientation", "bucket", "side", "t",
                  "passed"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_PRICE = 5.0
MIN_DOLLAR_VOLUME = 1e6
MIN_NAMES = 20
SESSIONS_BACK = 320          # build_panel needs 260 bars; 252-day metrics need a year
EVENT_FAMILIES = set(TABLE_FAMILY.values())
BASE_COLUMNS = {"atr_pct", "close", "log_dollar_volume"}


def _config() -> dict:
    with open(os.path.join(ROOT, "config.yaml")) as f:
        return (yaml.safe_load(f) or {}).get("leads", {}) or {}


def _write(df: pd.DataFrame, data_dir: str, live: dict | None = None,
           as_of: str | None = None, version: str | None = None,
           uni: Universe = UNIVERSES["all"]) -> None:
    """Write the leads and, at the same moment, the sidecar naming exactly the live set
    the leads were built from (so the page never pairs them with a newer results file)."""
    path = os.path.join(data_dir, f"{uni.leads_stem}.parquet")
    meta_path = os.path.join(data_dir, f"{uni.leads_stem}_meta.json")
    meta = {"as_of": as_of, "lab_version": version,
            "live": {f"{b}:{s}": [{"name": x.name, "family": x.family, "t": float(x.t)}
                                  for x in sigs]
                     for (b, s), sigs in (live or {}).items()}}
    df.to_parquet(path + ".tmp", index=False)
    with open(meta_path + ".tmp", "w") as f:
        json.dump(meta, f, indent=1)
    os.replace(path + ".tmp", path)
    os.replace(meta_path + ".tmp", meta_path)


def _complete_families(data_dir: str) -> set[str]:
    return {TABLE_FAMILY[t] for t in EventStore(data_dir).complete() if t in TABLE_FAMILY}


def producible_columns(with_events: bool) -> set[str]:
    """Columns build_lab_panel can produce: the catalog's plus the gate/level inputs,
    without the event columns when no event tables are loaded."""
    cols = set(full_registry().columns()) | BASE_COLUMNS
    return cols if with_events else cols - set(EVENT_COLUMNS)


def _drop(live: dict, keep, reason: str, progress) -> None:
    for key, sigs in live.items():
        dropped = [s.name for s in sigs if not keep(s)]
        if dropped:
            progress(f"bucket {key[0]} {key[1]}: skipping {dropped} ({reason})")
        live[key] = [s for s in sigs if keep(s)]


def today_frame(store, data_dir: str, columns: list[str], events,
                sessions_back: int = SESSIONS_BACK) -> tuple[str, pd.DataFrame]:
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    del bars_all
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    as_of, start = days[-1], days[max(0, len(days) - sessions_back)]
    secs = store._read_table("securities")
    common = secs[secs["type"] == "common"]
    tickers = sorted(t for t in store._ensure_bars_index() if t in set(common["ticker"]))
    bars = load_adjusted_bars(store, tickers, start, as_of, sessions=set(days))
    bench = load_benchmark(store, start, as_of, sessions=set(days))
    cols = sorted(set(columns) | BASE_COLUMNS)
    panel = build_lab_panel(bars, bench, cols, horizons=(1,), min_price=MIN_PRICE,
                            min_dollar_volume=MIN_DOLLAR_VOLUME, keep_from=as_of,
                            events=events, leaders=load_leader_context(data_dir, secs))
    today = panel[panel["date"] == as_of].copy()
    meta = common.set_index("ticker")[["sector", "market_cap"]]
    today = today.join(meta, on="ticker")
    today["dollar_volume"] = np.exp(today["log_dollar_volume"].astype("float64"))
    return as_of, today.reset_index(drop=True)


def _live_set(data_dir: str, uni: Universe, complete: set[str], progress):
    """(live signals, lab version) from the universe's lab results, minus event signals
    whose backfill is incomplete; None when that lab has never run."""
    lab_dir = os.path.join(data_dir, uni.lab_subdir)
    res_path = os.path.join(lab_dir, "results.parquet")
    if not os.path.exists(res_path):
        return None
    results = pd.read_parquet(res_path)
    live = live_signals(results)
    _drop(live, lambda s: s.family not in EVENT_FAMILIES or s.family in complete,
          "event backfill incomplete", progress)
    return live, lab_version(results, latest_run_date(lab_dir))


def _write_lists(today: pd.DataFrame, as_of: str, store, data_dir: str, levels: dict | None) -> None:
    """The buys (home page and practice) and the bigger-names shorts (practice): barstore.practice."""
    sigs = [full_registry().get(n) for n in practice.SIGNALS]
    from precompute_focus import _TAIL
    names = store._read_table("securities").drop_duplicates("ticker").set_index("ticker")["name"].fillna("")
    ranks = pd.DataFrame({s.name: signal_ranks(today, s.column, s.orientation, MIN_NAMES) for s in sigs})
    path = os.path.join(data_dir, "earnings_upcoming.parquet")
    due: dict = {}
    if os.path.exists(path):
        u = pd.read_parquet(path, columns=["ticker", "report_date"])
        u = u[u["report_date"] > as_of].sort_values("report_date").drop_duplicates("ticker")
        due = dict(zip(u["ticker"], u["report_date"]))
    since = (pd.Timestamp(as_of) - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    stop_mult, reward_mult = _bands(focus.BUCKET, levels)
    for side, stem in (("long", "practice_buys"), ("short", "practice_bigger")):
        x = practice.bigger(today, sigs, side)
        rank_of = ranks.set_index(today["ticker"])
        leads = []
        for i, r in enumerate(x.to_dict("records"), 1):
            t, close = r["ticker"], float(r["close"])
            row = {"rank": i, "ticker": t, "name": _TAIL.sub("", names.get(t) or t).strip(" ,-"),
                   "strength": float(r["strength"]), "close": close}
            if side == "long":
                past = store.history(t, since, as_of, as_of=as_of).drop_duplicates("date").set_index("date")["close"].tail(30)
                stop, target = trade_levels(close, float(r["atr_pct"]) * close, "long", stop_mult, reward_mult)
                row |= {"sector": r["sector"] if isinstance(r["sector"], str) else None, "market_cap": focus._num(r["market_cap"]),
                        "dollar_volume": focus._num(r["dollar_volume"]), "stop": float(stop), "target": float(target),
                        "why": focus.buy_reasons(past, rank_of.loc[t].to_dict()), "also": [],
                        "report_date": focus._soon(due.get(t), as_of), "chart": [round(float(v), 4) for v in past]}
            leads.append(row)
        path = os.path.join(data_dir, f"{stem}.json")
        with open(path + ".tmp", "w") as f:
            json.dump({"as_of": as_of, "leads": leads}, f, allow_nan=False)
        os.replace(path + ".tmp", path)


def _budget(cfg: dict) -> RiskBudget:
    risk = cfg.get("risk", {}) or {}
    return RiskBudget(equity=risk.get("account_equity"),
                      risk_per_trade_pct=risk.get("risk_per_trade_pct", 0.01),
                      max_position_pct=risk.get("max_position_pct", 0.20),
                      max_positions=risk.get("max_positions", 10),
                      max_per_sector=risk.get("max_per_sector", 3))


def run(data_dir: str, progress=print,
        universes: tuple[str, ...] = tuple(UNIVERSES)) -> dict[str, pd.DataFrame]:
    """Leads per universe name. Each universe uses only its own lab's passed signals and
    ranks only its own stocks (the large-cap lab legs were formed among large caps)."""
    t0 = time.time()
    complete = _complete_families(data_dir)
    unis = [universe(n) for n in universes]
    sets = {}
    out: dict[str, pd.DataFrame] = {}
    for uni in unis:
        got = _live_set(data_dir, uni, complete, progress)
        if got is None:
            progress(f"{uni.name}: no lab results — run scripts/run_signal_lab.py"
                     f"{'' if uni.name == 'all' else ' --universe ' + uni.name} first")
            out[uni.name] = pd.DataFrame(columns=LAB_LEAD_COLUMNS)
            _write(out[uni.name], data_dir,
                   live_signals(pd.DataFrame(columns=RESULT_COLUMNS)), uni=uni)
        else:
            sets[uni.name] = got
    needs_events = any(s.family in EVENT_FAMILIES for live, _ in sets.values()
                       for sigs in live.values() for s in sigs)
    events = load_event_tables(data_dir) if needs_events else None
    producible = producible_columns(events is not None)
    for live, _ in sets.values():
        if needs_events and events is None:
            _drop(live, lambda s: s.family not in EVENT_FAMILIES, "no event tables", progress)
        _drop(live, lambda s: s.column in producible, "column the panel cannot produce",
              progress)
    columns = sorted({s.column for live, _ in sets.values()
                      for sigs in live.values() for s in sigs})
    if not columns:
        for name, (live, version) in sets.items():
            progress(f"{name}: no live signals — writing an empty lead file")
            out[name] = pd.DataFrame(columns=LAB_LEAD_COLUMNS)
            _write(out[name], data_dir, live, version=version, uni=universe(name))
        return out
    store = BarStore(data_dir)
    frozen = {full_registry().get(n).column for n in practice.SIGNALS} & producible
    as_of, today = today_frame(store, data_dir, sorted({*columns, *frozen}), events)
    cfg = _config()
    budget = _budget(cfg)
    lab_cfg = cfg.get("lab", {}) or {}
    levels = {int(k): tuple(v) for k, v in (lab_cfg.get("levels") or {}).items()}
    if "all" in sets and events is not None:
        try:
            _write_lists(today, as_of, store, data_dir, levels or None)
        except Exception as e:                       # noqa: BLE001 — the lab leads must still be written
            progress(f"WARNING: buy and bigger-names lists failed: {type(e).__name__}: {e}")
    for name, (live, version) in sets.items():
        uni = universe(name)
        frame = today if uni.min_market_cap <= 0 else \
            today[today["market_cap"].astype("float64") >= uni.min_market_cap]
        leads = build_lab_leads(frame, live, as_of, version, budget,
                                top_n=int(lab_cfg.get("top_n", 20)), levels=levels or None,
                                min_names=MIN_NAMES, source=uni.source)
        _write(leads, data_dir, live, as_of=as_of, version=version, uni=uni)
        counts = leads.groupby(["bucket", "side"]).size().to_dict() if not leads.empty else {}
        progress(f"{name} lab leads {as_of} ({version}): {counts or 'none'} "
                 f"from {len(frame):,} gated tickers in {time.time() - t0:.0f}s")
        out[name] = leads
    return out


def main() -> int:
    args = sys.argv[1:]
    names = (args[args.index("--universe") + 1],) if "--universe" in args \
        else tuple(UNIVERSES)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    run(data_dir, universes=names)
    return 0


if __name__ == "__main__":
    sys.exit(main())
