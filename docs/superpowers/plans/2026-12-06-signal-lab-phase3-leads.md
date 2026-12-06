# Signal Lab Phase 3 — Leads From Validated Signals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every night, build long and short lead lists per holding-period bucket from the signals the lab validated, journal them with provenance, and show them on the Horizons page with Long/Short tabs — replacing the legacy setups on that page.

**Architecture:** The nightly computes today's signal values with the lab's own panel builder (`build_lab_panel` on the last ~320 sessions, the same code the lab tested — no second implementation). `barstore.lab.lab_leads` scores each ticker per bucket/side from the bucket/side's passing signals (oriented percentile ranks, averaged within family, then across families), keeps the top names under a sector cap, attaches ATR trade levels mirrored for shorts, and writes `data/lab_leads.parquet`. The ledger journals lab and legacy leads side by side with `source`, `lab_version`, `hold_bars`, and scores shorts as shorts. New API routes serve the lab leads; the Horizons page switches to them.

**Tech Stack:** Python 3.13, pandas, numpy, FastAPI, React + TypeScript + Tailwind (Vite), pytest.

**Spec:** `docs/superpowers/specs/2026-12-06-signal-lab-design.md`, section 3 "From signals to leads" (build-order item 3).

**Design addition (decided 2026-12-06, from the Phase-1 run record in docs/DECISIONS.md, consequence 2):** family cap — the score is the mean over FAMILIES of the mean over that family's live signals, so four reversal windows count once, not four times.

## Global Constraints

- Spec section 3 (verbatim): "1. Universe gate as above. 2. Score = equal-weight mean of the percentile ranks (0-1, oriented) of that bucket/side's live signals. A ticker missing more than half of them is skipped. 3. Top 20 (configurable), per-sector cap from `leads.py`. 4. Trade levels from the bucket's existing ATR stop/target bands; mirrored for shorts (stop above, target below); R:R. 5. Explanation: each contributing signal with the ticker's percentile." — with the family cap above replacing the flat mean in step 2.
- "A ticker may appear in several buckets. Long in one bucket and short in another is shown with a 'horizons disagree' flag."
- "Every lab lead is journaled in the existing ledger with `side`, contributing signals and `lab_version`. Legacy setups/composites continue to be journaled with `source=legacy` but are no longer shown as leads. A bucket/side with no live signal shows 'No validated signal yet'."
- A signal is live for a bucket/side when its row in `data/lab/results.parquet` has `passed == True` (spec: "A validated signal goes live automatically"). Phase 4 adds demotion; not in this plan.
- Universe gate = the lab's: RAW close >= $5 and RAW 20-day mean dollar volume >= $1M, common stocks.
- Signal values come from `barstore.lab.panel.build_lab_panel` — never a re-implementation.
- Event families are used only when their backfill is complete (`EventStore.complete()`), as in `scripts/run_signal_lab.py`.
- Do not change `src/barstore/lab/verdict.py`, `legs.py`, `evaluate.py`; do not change the legacy `leads_by_bucket.parquet` producer (`scripts/precompute_leads.py`) or its consumers (reports/research services).
- Tests: `.venv/bin/python -m pytest -q`; frontend: `cd webapp/frontend && npm run build` must pass.

---

### Task 1: Live signals and lab version

**Files:**
- Create: `src/barstore/lab/live.py`
- Test: `tests/test_lab_live.py`

**Interfaces:**
- Produces:
  - `LiveSignal` frozen dataclass: `name: str, family: str, column: str, orientation: int, t: float`
  - `live_signals(results: pd.DataFrame) -> dict[tuple[int, str], list[LiveSignal]]` — keyed (bucket, side), only `passed` rows, each list sorted by t descending; every bucket 2-7 × side present (empty list when none).
  - `lab_version(results: pd.DataFrame, run_date: str) -> str` — `f"{run_date}:{sha1[:8]}"` of the sorted `signal|bucket|side` strings of passing rows.
  - `latest_run_date(lab_dir: str) -> str` — newest `runs/<date>.md` stem, or `"unknown"`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_lab_live.py
import pandas as pd

from barstore.lab.live import LiveSignal, lab_version, latest_run_date, live_signals


def _results(rows):
    cols = ["signal", "family", "column", "orientation", "bucket", "side", "t", "passed"]
    return pd.DataFrame(rows, columns=cols)


R = _results([
    ["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
    ["earnings_surprise", "earnings", "eps_surprise", 1, 2, "short", 4.3, True],
    ["reversal_5d", "price_volume", "ret_5d", -1, 2, "short", 4.6, True],
    ["low_beta", "price_volume", "beta", -1, 2, "long", 2.0, False],
    ["reversal_1d", "price_volume", "ret_1d", -1, 3, "short", 5.4, True],
])


def test_live_signals_keeps_passing_rows_per_bucket_and_side_sorted_by_t():
    live = live_signals(R)
    assert [s.name for s in live[(2, "short")]] == ["reversal_1d", "reversal_5d",
                                                   "earnings_surprise"]
    assert live[(2, "long")] == []
    assert live[(7, "short")] == [] and len(live) == 12
    assert live[(3, "short")][0] == LiveSignal("reversal_1d", "price_volume", "ret_1d", -1, 5.4)


def test_lab_version_changes_only_with_the_live_set():
    a = lab_version(R, "2026-12-03")
    assert a.startswith("2026-12-03:") and len(a) == len("2026-12-03:") + 8
    shuffled = R.sample(frac=1.0, random_state=1)
    assert lab_version(shuffled, "2026-12-03") == a
    fewer = R[R["signal"] != "reversal_5d"]
    assert lab_version(fewer, "2026-12-03") != a


def test_latest_run_date(tmp_path):
    assert latest_run_date(str(tmp_path)) == "unknown"
    runs = tmp_path / "runs"
    runs.mkdir()
    for d in ("2026-11-26", "2026-12-03"):
        (runs / f"{d}.md").write_text("x")
    (runs / "2026-12-03.parquet").write_text("x")
    assert latest_run_date(str(tmp_path)) == "2026-12-03"
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_lab_live.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.live'`

- [ ] **Step 3: Implement**

```python
# src/barstore/lab/live.py
"""Which signals are live for each bucket and side, and a version stamp for that set.

Spec section 2: "A validated signal goes live automatically." Phase 3 reads the lab's
latest results; Phase 4 adds demotion on live performance. The version stamp goes on
every journaled lab lead, so a change in results can be traced to a change in the set.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

import pandas as pd

from barstore.lab.registry import BUCKET_HORIZONS, SIDES


@dataclass(frozen=True)
class LiveSignal:
    name: str
    family: str
    column: str
    orientation: int
    t: float


def live_signals(results: pd.DataFrame) -> dict[tuple[int, str], list[LiveSignal]]:
    out: dict[tuple[int, str], list[LiveSignal]] = {
        (b, s): [] for b in BUCKET_HORIZONS for s in SIDES}
    passed = results[results["passed"].astype(bool)].sort_values("t", ascending=False)
    for r in passed.itertuples(index=False):
        key = (int(r.bucket), str(r.side))
        if key in out:
            out[key].append(LiveSignal(str(r.signal), str(r.family), str(r.column),
                                       int(r.orientation), float(r.t)))
    return out


def lab_version(results: pd.DataFrame, run_date: str) -> str:
    passed = results[results["passed"].astype(bool)]
    keys = sorted(f"{r.signal}|{int(r.bucket)}|{r.side}" for r in passed.itertuples(index=False))
    digest = hashlib.sha1("\n".join(keys).encode()).hexdigest()[:8]
    return f"{run_date}:{digest}"


def latest_run_date(lab_dir: str) -> str:
    runs = os.path.join(lab_dir, "runs")
    if not os.path.isdir(runs):
        return "unknown"
    stems = sorted(f[:-3] for f in os.listdir(runs) if f.endswith(".md"))
    return stems[-1] if stems else "unknown"
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_lab_live.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/live.py tests/test_lab_live.py
git commit -m "feat(lab): live signals per bucket/side and a lab version stamp"
```

---

### Task 2: Scoring and lead construction

**Files:**
- Create: `src/barstore/lab/lab_leads.py`
- Test: `tests/test_lab_leads.py`

**Interfaces:**
- Consumes: `LiveSignal` (Task 1); `barstore.horizons.get(bucket)` → `Horizon` with `.name`, `.label`, `.stop_atr: tuple[float, float]`; `barstore.leads.RiskBudget` (`.size(entry, stop)`, `.max_per_sector`).
- Produces:
  - `LAB_LEAD_COLUMNS: list[str]` = legacy `LEAD_COLUMNS` + `["side", "source", "lab_version", "hold_bars", "signals", "disagree"]`
  - `score_side(today: pd.DataFrame, signals: list[LiveSignal], side: str) -> pd.DataFrame` — index = today's index; columns `score` (float, NaN when skipped) and `explain` (list of dicts `{signal, family, percentile}` with the ticker's oriented percentile, 0-1, rounded to 3 decimals).
  - `trade_levels(close: float, atr: float, side: str, stop_mult: float, reward_mult: float) -> tuple[float, float]` (stop, target).
  - `build_lab_leads(today, live, as_of, lab_version, budget, top_n=20, levels=None) -> pd.DataFrame` with `LAB_LEAD_COLUMNS`. `today` has one row per ticker: `ticker, sector, close, atr_pct, dollar_volume, market_cap` + every live signal column. `levels`: optional `{bucket: (stop_mult, reward_mult)}` overriding the default `(horizon.stop_atr[0], horizon.stop_atr[1] * 2)` — the same bands the legacy composite buckets use (`leads._composite_leads`).

Definitions (the tests pin these):
- Percentile of signal `s` for a ticker = `rank(orientation × value, pct=True)` over today's rows with a value (average ties). Long strength = percentile; short strength = `1 − percentile + 1/n` where `n` is the count of rows with a value (so the most extreme short-side name scores 1.0, mirroring the long side).
- Family strength = mean of its signals' strengths (NaN ignored). Score = mean of family strengths (NaN ignored). A ticker with more than half of the bucket/side's signals missing gets NaN (skipped).
- Leads per (bucket, side): rows with a score, sorted by score descending, one per ticker, at most `budget.max_per_sector` per sector, top `top_n`.
- Levels: entry = close; atr = atr_pct × close; long stop = close − stop_mult·atr, target = close + reward_mult·atr; short stop = close + stop_mult·atr, target = close − reward_mult·atr. Rows with atr ≤ 0 or NaN are dropped. `rr = reward_mult / stop_mult`.
- `hold_bars` = the bucket's main lab horizon (`BUCKET_HORIZONS[bucket][0]`: 2, 5, 21, 63, 126, 252).
- `setup` = `f"lab_{side}"`, `direction` = side, `source` = `"lab"`, `strength` = score, `regime` = None.
- `signals` = JSON string of the explain list; `rationale` = `"; ".join(f"{signal} {percentile:.0%}")` for that ticker.
- `disagree` = JSON list of `"b{bucket} {side}"` strings for the OTHER side's leads of the same ticker in any bucket (empty list `"[]"` when none).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_lab_leads.py
import json
import math

import numpy as np
import pandas as pd
import pytest

from barstore.lab.lab_leads import (LAB_LEAD_COLUMNS, build_lab_leads, score_side,
                                    trade_levels)
from barstore.lab.live import LiveSignal
from barstore.leads import RiskBudget

REV1 = LiveSignal("reversal_1d", "price_volume", "ret_1d", -1, 5.0)
REV5 = LiveSignal("reversal_5d", "price_volume", "ret_5d", -1, 4.6)
EARN = LiveSignal("earnings_surprise", "earnings", "eps_surprise", 1, 4.3)


def _today(n=10):
    t = [f"T{i}" for i in range(n)]
    return pd.DataFrame({
        "ticker": t, "sector": ["Tech"] * 3 + ["Health"] * (n - 3),
        "close": 100.0, "atr_pct": 0.02, "dollar_volume": 5e6, "market_cap": 1e10,
        "ret_1d": np.linspace(-0.05, 0.05, n),          # T9 ran up most
        "ret_5d": np.linspace(-0.10, 0.10, n),
        "eps_surprise": np.linspace(0.2, -0.2, n),      # T9 missed most
    })


def test_score_short_side_prefers_the_names_the_signals_point_at():
    s = score_side(_today(), [REV1, REV5, EARN], "short")
    assert s["score"].idxmax() == 9 and s["score"].idxmin() == 0
    assert s.loc[9, "score"] == pytest.approx(1.0)
    ex = {e["signal"]: e["percentile"] for e in s.loc[9, "explain"]}
    assert ex == {"reversal_1d": 0.1, "reversal_5d": 0.1, "earnings_surprise": 0.1}


def test_family_cap_weights_families_not_signals():
    today = _today()
    today["eps_surprise"] = np.linspace(-0.2, 0.2, 10)   # earnings now favours T0
    s = score_side(today, [REV1, REV5, EARN], "short")
    # price family -> T9 strongest, earnings family -> T0 strongest: equal family weight
    assert s.loc[9, "score"] == pytest.approx(s.loc[0, "score"])


def test_more_than_half_missing_is_skipped():
    today = _today()
    today.loc[3, ["ret_1d", "ret_5d"]] = np.nan          # 2 of 3 missing
    today.loc[4, "eps_surprise"] = np.nan                # 1 of 3 missing
    s = score_side(today, [REV1, REV5, EARN], "short")
    assert math.isnan(s.loc[3, "score"]) and not math.isnan(s.loc[4, "score"])


def test_trade_levels_mirror_for_shorts():
    assert trade_levels(100.0, 2.0, "long", 1.0, 3.0) == (98.0, 106.0)
    assert trade_levels(100.0, 2.0, "short", 1.0, 3.0) == (102.0, 94.0)


def test_build_lab_leads_shapes_caps_and_flags():
    live = {(b, s): [] for b in range(2, 8) for s in ("long", "short")}
    live[(2, "short")] = [REV1, REV5, EARN]
    live[(3, "long")] = [LiveSignal("follow", "price_volume", "ret_1d", 1, 3.1)]
    out = build_lab_leads(_today(), live, "2026-12-04", "2026-12-03:abcd1234",
                          RiskBudget(max_per_sector=2), top_n=5)
    assert list(out.columns) == LAB_LEAD_COLUMNS
    short2 = out[(out["bucket"] == 2) & (out["side"] == "short")]
    assert len(short2) == 4                              # 2 Health (T9, T8) + 2 Tech (T2, T1)
    assert short2["ticker"].iloc[0] == "T9"
    r = short2.iloc[0]
    assert r["direction"] == "short" and r["source"] == "lab" and r["setup"] == "lab_short"
    assert r["stop"] > r["entry"] > r["target"]
    assert r["hold_bars"] == 2 and r["lab_version"] == "2026-12-03:abcd1234"
    assert r["rr"] == pytest.approx(3.0)                 # bucket 2 bands (1.0, 1.5*2)
    assert {e["signal"] for e in json.loads(r["signals"])} == \
        {"reversal_1d", "reversal_5d", "earnings_surprise"}
    assert "reversal_1d" in r["rationale"]
    assert json.loads(r["disagree"]) == ["b3 long"]      # T9 is also a bucket-3 long
    assert (short2.groupby("sector").size() <= 2).all()
    assert out[(out["bucket"] == 4)].empty               # no live signal there


def test_no_live_signals_gives_an_empty_frame_with_columns():
    live = {(b, s): [] for b in range(2, 8) for s in ("long", "short")}
    out = build_lab_leads(_today(), live, "2026-12-04", "v", RiskBudget())
    assert out.empty and list(out.columns) == LAB_LEAD_COLUMNS
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_lab_leads.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.lab_leads'`

- [ ] **Step 3: Implement**

```python
# src/barstore/lab/lab_leads.py
"""Leads built from the signals the lab validated (spec section 3).

For each bucket and side, every ticker is scored from that bucket/side's live signals:
the oriented percentile of each signal (short side mirrored, so the most extreme name
scores 1.0 either way), averaged within its family, then across families. The family
step is the cap recorded in docs/DECISIONS.md (2026-12-06): four reversal windows are one
idea and must not outvote an earnings signal four to one. A ticker missing more than half
of the signals is skipped. The best names, under a per-sector cap, get ATR trade levels
from the bucket's bands, mirrored for shorts.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from barstore import horizons as H
from barstore.leads import LEAD_COLUMNS, RiskBudget
from barstore.lab.live import LiveSignal
from barstore.lab.registry import BUCKET_HORIZONS

LAB_LEAD_COLUMNS = LEAD_COLUMNS + ["side", "source", "lab_version", "hold_bars",
                                   "signals", "disagree"]


def score_side(today: pd.DataFrame, signals: list[LiveSignal], side: str) -> pd.DataFrame:
    strengths, families, pct = {}, {}, {}
    for s in signals:
        v = s.orientation * today[s.column].astype("float64")
        p = v.rank(pct=True)
        pct[s.name] = p
        n = int(v.notna().sum())
        strengths[s.name] = p if side == "long" else (1.0 - p + 1.0 / n if n else p)
        families.setdefault(s.family, []).append(s.name)
    st = pd.DataFrame(strengths, index=today.index)
    fam = pd.DataFrame({f: st[names].mean(axis=1) for f, names in families.items()},
                       index=today.index)
    score = fam.mean(axis=1)
    missing = st.isna().sum(axis=1)
    score[missing > len(signals) / 2] = np.nan
    explain = [[{"signal": s.name, "family": s.family,
                 "percentile": round(float(pct[s.name].iloc[i]), 3)}
                for s in signals if pd.notna(pct[s.name].iloc[i])]
               for i in range(len(today))]
    return pd.DataFrame({"score": score, "explain": explain}, index=today.index)


def trade_levels(close: float, atr: float, side: str, stop_mult: float,
                 reward_mult: float) -> tuple[float, float]:
    if side == "long":
        return close - stop_mult * atr, close + reward_mult * atr
    return close + stop_mult * atr, close - reward_mult * atr


def _bands(bucket: int, levels: dict | None) -> tuple[float, float]:
    if levels and bucket in levels:
        return tuple(levels[bucket])
    sa = H.get(bucket).stop_atr
    return float(sa[0]), float(sa[1]) * 2.0


def build_lab_leads(today: pd.DataFrame, live: dict, as_of: str, lab_version: str,
                    budget: RiskBudget, top_n: int = 20,
                    levels: dict | None = None) -> pd.DataFrame:
    rows = []
    for (bucket, side), signals in sorted(live.items()):
        if not signals:
            continue
        s = score_side(today, signals, side)
        cand = today.assign(score=s["score"], explain=s["explain"]).dropna(subset=["score"])
        cand = cand[(cand["atr_pct"] > 0) & (cand["close"] > 0)]
        cand = cand.sort_values("score", ascending=False).drop_duplicates("ticker")
        if budget.max_per_sector:
            cand = cand.groupby(cand["sector"].fillna("(none)"), group_keys=False,
                                sort=False).head(budget.max_per_sector)
            cand = cand.sort_values("score", ascending=False)
        cand = cand.head(top_n)
        horizon = H.get(bucket)
        stop_mult, reward_mult = _bands(bucket, levels)
        for r in cand.itertuples(index=False):
            close, atr = float(r.close), float(r.atr_pct) * float(r.close)
            stop, target = trade_levels(close, atr, side, stop_mult, reward_mult)
            shares, dollars, risk_dollars = budget.size(close, stop)
            explain = r.explain
            rows.append({
                "as_of": as_of, "regime": None, "bucket": bucket,
                "bucket_name": horizon.name, "horizon_label": horizon.label,
                "ticker": r.ticker, "sector": r.sector, "setup": f"lab_{side}",
                "direction": side, "strength": float(r.score),
                "entry": close, "stop": stop, "target": target,
                "risk_per_share": abs(close - stop), "reward_per_share": abs(target - close),
                "rr": reward_mult / stop_mult, "risk_atr": stop_mult, "reward_atr": reward_mult,
                "shares": shares, "position_dollars": dollars, "risk_dollars": risk_dollars,
                "risk_pct_of_equity": (risk_dollars / budget.equity)
                if (risk_dollars and budget.equity) else None,
                "atr_pct": float(r.atr_pct), "adr_pct": None,
                "dollar_volume": getattr(r, "dollar_volume", None),
                "market_cap": getattr(r, "market_cap", None),
                "rationale": "; ".join(f"{e['signal']} {e['percentile']:.0%}" for e in explain),
                "side": side, "source": "lab", "lab_version": lab_version,
                "hold_bars": BUCKET_HORIZONS[bucket][0],
                "signals": json.dumps(explain), "disagree": "[]",
            })
    out = pd.DataFrame(rows, columns=LAB_LEAD_COLUMNS)
    if out.empty:
        return out
    where: dict[str, list[tuple[int, str]]] = {}
    for t, b, sd in zip(out["ticker"], out["bucket"], out["side"]):
        where.setdefault(t, []).append((int(b), sd))
    out["disagree"] = [json.dumps([f"b{b} {s}" for b, s in where[t] if s != side])
                       for t, side in zip(out["ticker"], out["side"])]
    return out
```


- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_lab_leads.py -v -W error`
Expected: 6 PASS

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/lab_leads.py tests/test_lab_leads.py
git commit -m "feat(lab): score bucket/side leads from live signals with a family cap"
```

---

### Task 3: Nightly producer — today's panel and data/lab_leads.parquet

**Files:**
- Create: `scripts/precompute_lab_leads.py`
- Modify: `scripts/run_nightly.sh` (one step after `precompute_leads.py`, before `update_ledger.py`)
- Modify: `config.yaml` (add `leads.lab` block)
- Test: `tests/test_precompute_lab_leads.py`

**Interfaces:**
- Consumes: Tasks 1-2; `barstore.lab.panel.load_adjusted_bars(store, tickers, start, end, sessions=None)`, `build_lab_panel(bars, bench, columns, horizons=..., min_price, min_dollar_volume, chunk, keep_from, events)`, `load_benchmark(store, start, end, sessions)`; `barstore.lab.event_signals.load_event_tables`; `barstore.events.tables.EventStore(...).complete()`; `barstore.lab.catalog.TABLE_FAMILY` (table → family map added in Phase 2; if it is named differently, read `catalog.py` and use the existing map); `barstore.sessions.session_coverage`, `MIN_COVERAGE`; `barstore.leads.RiskBudget`.
- Produces: `run(data_dir: str, progress=print) -> pd.DataFrame` (the leads written) and `today_frame(store, data_dir, columns, events, sessions_back=320) -> tuple[str, pd.DataFrame]` (as_of, one row per gated ticker).

Behaviour:
- `results.parquet` missing → write an empty `lab_leads.parquet` with `LAB_LEAD_COLUMNS` and return.
- Columns needed = every live signal column ∪ `{"atr_pct", "close"}`. Event tables are passed only when at least one live signal belongs to an event family; families limited to complete ones (a live signal whose family is incomplete is dropped with a log line).
- Sessions: same session filter as `run_signal_lab.run` (coverage ≥ `MIN_COVERAGE`); as_of = last session; load the last `sessions_back` sessions for common stocks; `build_lab_panel(..., horizons=(1,), min_price=cfg 5.0, min_dollar_volume=cfg 1e6, keep_from=as_of, events=...)`; keep rows dated as_of.
- Join `sector` and `market_cap` from securities; `dollar_volume` = RAW 20-day mean dollar volume (`barstore.lab.price_signals.raw_dollar_volume_20`) — compute it on the bars before `build_lab_panel` trims, or recompute from the as_of-window bars: simplest is to request `"log_dollar_volume"` as an extra column and set `dollar_volume = exp(log_dollar_volume)`.
- Config `leads.lab`: `top_n` (default 20), optional `levels: {bucket: [stop_mult, reward_mult]}`. Risk from `leads.risk` (same as legacy).
- Writes `data/lab_leads.parquet` (atomic: tmp + os.replace). Prints per bucket/side counts and the lab_version.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_precompute_lab_leads.py
import os

import pandas as pd

import precompute_lab_leads as pl
from barstore.lab.lab_leads import LAB_LEAD_COLUMNS
from demo_data import generate_demo_store


def _results(rows):
    cols = ["signal", "family", "column", "orientation", "bucket", "side", "t", "passed"]
    return pd.DataFrame(rows, columns=cols)


def _store(tmp_path, results=None):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=4, years=2)
    if results is not None:
        os.makedirs(os.path.join(d, "lab", "runs"), exist_ok=True)
        results.to_parquet(os.path.join(d, "lab", "results.parquet"), index=False)
        open(os.path.join(d, "lab", "runs", "2026-12-03.md"), "w").write("x")
    return d


def test_no_results_writes_an_empty_file(tmp_path):
    d = _store(tmp_path)
    out = pl.run(d, progress=lambda *a: None)
    assert out.empty
    got = pd.read_parquet(os.path.join(d, "lab_leads.parquet"))
    assert list(got.columns) == LAB_LEAD_COLUMNS


def test_builds_short_leads_from_live_price_signals(tmp_path, monkeypatch):
    res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
                    ["low_beta", "price_volume", "beta", -1, 3, "long", 2.0, False]])
    d = _store(tmp_path, res)
    monkeypatch.setattr(pl, "MIN_PRICE", 1.0)
    monkeypatch.setattr(pl, "MIN_DOLLAR_VOLUME", 0.0)
    out = pl.run(d, progress=lambda *a: None)
    assert not out.empty
    assert set(out["bucket"]) == {2} and set(out["side"]) == {"short"}
    assert out["as_of"].nunique() == 1
    assert (out["stop"] > out["entry"]).all()
    assert out["lab_version"].iloc[0].startswith("2026-12-03:")
    assert out["sector"].notna().all()
    saved = pd.read_parquet(os.path.join(d, "lab_leads.parquet"))
    assert len(saved) == len(out)


def test_nightly_runs_lab_leads_between_legacy_leads_and_the_ledger():
    sh = open(os.path.join(os.path.dirname(pl.__file__), "run_nightly.sh")).read()
    assert sh.index("precompute_leads.py") < sh.index("precompute_lab_leads.py") \
        < sh.index("update_ledger.py")
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_precompute_lab_leads.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'precompute_lab_leads'`

- [ ] **Step 3: Implement**

```python
# scripts/precompute_lab_leads.py
"""Nightly: long and short leads per bucket from the lab's validated signals.

Reads data/lab/results.parquet (the weekly lab run), computes TODAY's value of every live
signal with the lab's own panel builder on the last ~320 sessions (the same code the lab
tested — no second implementation), scores and constructs leads (barstore.lab.lab_leads)
and writes data/lab_leads.parquet. No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_lab_leads.py
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                      # noqa: E402
from barstore.events.tables import EventStore                     # noqa: E402
from barstore.lab.catalog import TABLE_FAMILY                     # noqa: E402
from barstore.lab.event_signals import load_event_tables          # noqa: E402
from barstore.lab.lab_leads import LAB_LEAD_COLUMNS, build_lab_leads  # noqa: E402
from barstore.lab.live import lab_version, latest_run_date, live_signals  # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars, load_benchmark  # noqa: E402
from barstore.leads import RiskBudget                              # noqa: E402
from barstore.store.barstore import BarStore                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_PRICE = 5.0
MIN_DOLLAR_VOLUME = 1e6
SESSIONS_BACK = 320          # build_panel needs 260 bars; 252-day metrics need a year
EVENT_FAMILIES = set(TABLE_FAMILY.values())


def _config() -> dict:
    with open(os.path.join(ROOT, "config.yaml")) as f:
        return (yaml.safe_load(f) or {}).get("leads", {}) or {}


def _write(df: pd.DataFrame, data_dir: str) -> None:
    path = os.path.join(data_dir, "lab_leads.parquet")
    df.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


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
    cols = sorted(set(columns) | {"atr_pct", "close", "log_dollar_volume"})
    panel = build_lab_panel(bars, bench, cols, horizons=(1,), min_price=MIN_PRICE,
                            min_dollar_volume=MIN_DOLLAR_VOLUME, keep_from=as_of,
                            events=events)
    today = panel[panel["date"] == as_of].copy()
    meta = common.set_index("ticker")[["sector", "market_cap"]]
    today = today.join(meta, on="ticker")
    today["dollar_volume"] = np.exp(today["log_dollar_volume"].astype("float64"))
    return as_of, today.reset_index(drop=True)


def run(data_dir: str, progress=print) -> pd.DataFrame:
    t0 = time.time()
    lab_dir = os.path.join(data_dir, "lab")
    res_path = os.path.join(lab_dir, "results.parquet")
    if not os.path.exists(res_path):
        progress("no lab results — run scripts/run_signal_lab.py first")
        empty = pd.DataFrame(columns=LAB_LEAD_COLUMNS)
        _write(empty, data_dir)
        return empty
    results = pd.read_parquet(res_path)
    live = live_signals(results)
    complete = {TABLE_FAMILY[t] for t in EventStore(data_dir).complete() if t in TABLE_FAMILY}
    for key, sigs in live.items():
        dropped = [s.name for s in sigs if s.family in EVENT_FAMILIES and s.family not in complete]
        if dropped:
            progress(f"bucket {key[0]} {key[1]}: skipping {dropped} (event backfill incomplete)")
        live[key] = [s for s in sigs if s.name not in dropped]
    columns = sorted({s.column for sigs in live.values() for s in sigs})
    if not columns:
        progress("no live signals — writing an empty lead file")
        empty = pd.DataFrame(columns=LAB_LEAD_COLUMNS)
        _write(empty, data_dir)
        return empty
    needs_events = any(s.family in EVENT_FAMILIES for sigs in live.values() for s in sigs)
    events = load_event_tables(data_dir) if needs_events else None
    store = BarStore(data_dir)
    as_of, today = today_frame(store, data_dir, columns, events)
    cfg = _config()
    risk = cfg.get("risk", {}) or {}
    budget = RiskBudget(equity=risk.get("account_equity"),
                        risk_per_trade_pct=risk.get("risk_per_trade_pct", 0.01),
                        max_position_pct=risk.get("max_position_pct", 0.20),
                        max_positions=risk.get("max_positions", 10),
                        max_per_sector=risk.get("max_per_sector", 3))
    lab_cfg = cfg.get("lab", {}) or {}
    levels = {int(k): tuple(v) for k, v in (lab_cfg.get("levels") or {}).items()}
    version = lab_version(results, latest_run_date(lab_dir))
    leads = build_lab_leads(today, live, as_of, version, budget,
                            top_n=int(lab_cfg.get("top_n", 20)), levels=levels or None)
    _write(leads, data_dir)
    counts = leads.groupby(["bucket", "side"]).size().to_dict() if not leads.empty else {}
    progress(f"lab leads {as_of} ({version}): {counts or 'none'} "
             f"from {len(today):,} gated tickers in {time.time() - t0:.0f}s")
    return leads


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    run(data_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

`config.yaml`, inside the `leads:` block (after `top_n: 25`):

```yaml
  lab:
    top_n: 20              # leads per bucket and side, from validated signals (spec section 3)
    # levels: {2: [1.0, 3.0]}   # optional per-bucket [stop_atr, reward_atr]; default =
    #                           # horizon stop_atr[0] and stop_atr[1] * 2 (as composites)
```

`scripts/run_nightly.sh`, directly after the `precompute_leads.py` line:

```bash
# lab leads: long/short per bucket from the signals the signal lab validated (lab Phase 3)
.venv/bin/python scripts/precompute_lab_leads.py  >> "$LOG" 2>&1
```

If `TABLE_FAMILY` does not exist under that name in `barstore.lab.catalog`, read the Phase-2 code (`scripts/run_signal_lab.py`, `catalog.full_registry`) and import the existing table→family map — report the name used.

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_precompute_lab_leads.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/precompute_lab_leads.py scripts/run_nightly.sh config.yaml tests/test_precompute_lab_leads.py
git commit -m "feat(lab): nightly lab leads from validated signals"
```

---

### Task 4: Ledger — source, side-aware outcomes, provenance

**Files:**
- Modify: `src/barstore/ledger.py`
- Modify: `scripts/update_ledger.py`
- Test: `tests/test_ledger_lab.py` (new; leave `tests/test_ledger.py` passing)

**Interfaces:**
- Produces:
  - `JOURNAL_COLUMNS` gains `"source", "lab_version", "hold_bars", "signals"` (appended at the end).
  - `OUTCOME_COLUMNS` gains `"source"` after `"direction"`.
  - `journal_leads(leads, journaled_at, code_version="", source=None)` — when `source` is given it overrides; otherwise uses the leads' `source` column, defaulting to `"legacy"`.
  - `normalize_journal(journal) -> DataFrame` — fills missing `source` with `"legacy"`, missing `hold_bars` with NaN, missing `lab_version`/`signals` with `""`; used on read so old rows keep working.
  - `evaluate(...)`: per-row `max_bars = int(hold_bars)` when present and > 0, else the `max_bars` argument; `fwd_{h}d` is the return in the TRADE's direction (negated for shorts); `excess_{h}d` = trade return minus the benchmark's return in the same direction (short: `spy_fwd − raw_fwd`); outcome row carries `source`.
  - `update_ledger.py`: journals `leads_by_bucket.parquet` (source legacy) AND `lab_leads.parquet` (source lab) when present; dedupe key `["as_of", "ticker", "bucket", "setup", "direction", "source"]`; the printed expectancy and decay tables group by a `book` key `f"{source}:b{bucket}:{direction}"`.
  - `summarize(outcomes, by)` and `decay_by_horizon(outcomes, grid, by="bucket")` accept the column name to group by (decay gains a `by` parameter; default unchanged).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_ledger_lab.py
import numpy as np
import pandas as pd
import pytest

from barstore.ledger import (JOURNAL_COLUMNS, OUTCOME_COLUMNS, decay_by_horizon, evaluate,
                             journal_leads, normalize_journal)


def _bars(closes, start="2024-01-01"):
    """Each bar opens at the previous close, so a day's move shows in its return."""
    d = pd.bdate_range(start, periods=len(closes)).strftime("%Y-%m-%d")
    c = np.asarray(closes, dtype=float)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"date": d, "open": o, "high": np.maximum(o, c) * 1.001,
                         "low": np.minimum(o, c) * 0.999, "close": c, "volume": 1e6})


def _lead(direction, source, hold_bars, stop, target):
    return pd.DataFrame([{"as_of": "2024-01-01", "regime": None, "bucket": 2,
                          "bucket_name": "x", "ticker": "A", "sector": "Tech",
                          "setup": f"lab_{direction}", "direction": direction,
                          "strength": 0.9, "entry": 100.0, "stop": stop, "target": target,
                          "rr": 3.0, "risk_atr": 1.0, "reward_atr": 3.0, "atr_pct": 0.02,
                          "dollar_volume": 1e7, "market_cap": 1e10, "source": source,
                          "lab_version": "v1", "hold_bars": hold_bars,
                          "signals": "[]"}])


def test_journal_carries_provenance_and_defaults_legacy():
    j = journal_leads(_lead("short", "lab", 2, 103.0, 91.0), "2024-01-02", "abc")
    assert list(j.columns) == JOURNAL_COLUMNS
    assert j.loc[0, "source"] == "lab" and j.loc[0, "hold_bars"] == 2
    legacy = _lead("long", "lab", 2, 97.0, 109.0).drop(columns=["source"])
    assert journal_leads(legacy, "2024-01-02")["source"].iloc[0] == "legacy"


def test_normalize_old_journal_rows():
    old = pd.DataFrame([{"as_of": "2024-01-01", "ticker": "A", "bucket": 2, "setup": "x",
                         "direction": "long", "entry": 1.0, "stop": 0.9, "target": 1.2}])
    n = normalize_journal(old)
    assert n["source"].iloc[0] == "legacy" and np.isnan(n["hold_bars"].iloc[0])


def test_short_outcomes_are_scored_in_the_trade_direction():
    closes = [100, 98, 96, 95, 94, 94] + [94] * 70         # the stock falls 6%
    spy = _bars([100] * 6 + [100] * 70)                    # SPY flat
    j = journal_leads(_lead("short", "lab", 2, 103.0, 91.0), "2024-01-02")
    out = evaluate(j, {"A": _bars(closes)}, benchmark=spy)
    r = out.iloc[0]
    assert r["source"] == "lab"
    assert r["fwd_1d"] == pytest.approx(0.02)              # entry 01-02 open 100, close 98
    assert r["excess_1d"] == pytest.approx(0.02)           # SPY flat
    assert r["bars_held"] == 2                             # horizon exit at hold_bars
    assert r["exit_reason"] == "horizon" and r["r_multiple"] > 0
    assert list(out.columns) == OUTCOME_COLUMNS


def test_long_outcomes_unchanged():
    closes = [100, 102, 104] + [104] * 71                  # entry 01-02 open 100, close 102
    spy = _bars([100] * 74)
    j = journal_leads(_lead("long", "legacy", np.nan, 97.0, 109.0), "2024-01-02")
    r = evaluate(j, {"A": _bars(closes)}, benchmark=spy).iloc[0]
    assert r["fwd_1d"] == pytest.approx(0.02) and r["excess_1d"] == pytest.approx(0.02)


def test_decay_groups_by_any_column():
    o = pd.DataFrame({"book": ["lab:b2:short", "legacy:b2:long"], "bucket": [2, 2],
                      **{f"fwd_{h}d": [0.01, -0.01] for h in (1, 3, 5, 10, 21, 63)}})
    d = decay_by_horizon(o, by="book")
    assert set(d["book"]) == {"lab:b2:short", "legacy:b2:long"}
```

Before writing these, read `horizon_returns` and `simulate_trade` in `src/barstore/ledger.py` to confirm entry is the next bar's open after `as_of` and that `fwd_{h}d = close[h-1]/entry - 1` (the test's expected values assume exactly that: entry = open of 2024-01-02 = 100, close of that bar = 100 → fwd_1d for the falling series uses the first post-entry close). If the existing convention differs, keep the convention and fix the test's expected numbers, stating the arithmetic in the report.

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_ledger_lab.py -v`
Expected: FAIL (ImportError on `normalize_journal` / column assertions)

- [ ] **Step 3: Implement**

In `src/barstore/ledger.py`:

```python
JOURNAL_COLUMNS = [
    "journaled_at", "as_of", "regime", "bucket", "bucket_name", "ticker", "sector",
    "setup", "direction", "strength", "entry", "stop", "target", "rr",
    "risk_atr", "reward_atr", "atr_pct", "dollar_volume", "market_cap", "code_version",
    "source", "lab_version", "hold_bars", "signals",
]

OUTCOME_COLUMNS = (
    ["as_of", "ticker", "bucket", "setup", "regime", "direction", "source", "entry_px"]
    + [f"fwd_{h}d" for h in GRID]
    + [f"excess_{h}d" for h in GRID]
    + ["exit_reason", "exit_px", "bars_held", "realized_return", "r_multiple", "worked"]
)

_PROVENANCE_DEFAULTS = {"source": "legacy", "lab_version": "", "hold_bars": np.nan,
                        "signals": ""}


def normalize_journal(journal: pd.DataFrame) -> pd.DataFrame:
    """Old journal rows predate lab leads: they are legacy, with no lab provenance."""
    j = journal.copy()
    for col, default in _PROVENANCE_DEFAULTS.items():
        if col not in j.columns:
            j[col] = default
        elif col == "source":
            j[col] = j[col].fillna("legacy").replace("", "legacy")
    return j


def journal_leads(leads: pd.DataFrame, journaled_at: str,
                  code_version: str = "", source: str | None = None) -> pd.DataFrame:
    """(docstring unchanged, plus:) `source` overrides the leads' own `source` column;
    leads without one are legacy."""
    if leads is None or leads.empty:
        return pd.DataFrame(columns=JOURNAL_COLUMNS)
    leads = normalize_journal(leads)
    out = pd.DataFrame({c: leads.get(c) for c in JOURNAL_COLUMNS
                        if c not in ("journaled_at", "code_version")})
    if source is not None:
        out["source"] = source
    out["journaled_at"] = journaled_at
    out["code_version"] = code_version
    return out[JOURNAL_COLUMNS]
```

In `evaluate`, replace the loop body's trade/outcome part with:

```python
        direction = str(r.get("direction") or "long").lower()
        sign = -1.0 if direction in ("short", "sell") else 1.0
        hb = r.get("hold_bars")
        hold = int(hb) if hb is not None and pd.notna(hb) and hb > 0 else max_bars
        trade = simulate_trade(bars, r["as_of"], r["entry"], r["stop"], r["target"],
                               direction, hold)
        row = {
            "as_of": r["as_of"], "ticker": r["ticker"], "bucket": r["bucket"],
            "setup": r.get("setup"), "regime": r.get("regime"),
            "direction": direction, "source": r.get("source") or "legacy",
            "entry_px": h["entry_px"],
            "exit_reason": trade.exit_reason, "exit_px": trade.exit_px,
            "bars_held": trade.bars_held, "realized_return": trade.realized_return,
            "r_multiple": trade.r_multiple,
        }
        for g in grid:
            raw = h.get(f"fwd_{g}d")
            fwd = sign * raw if raw is not None else None
            row[f"fwd_{g}d"] = fwd
            b = bench_h.get(f"fwd_{g}d")
            row[f"excess_{g}d"] = (fwd - sign * b) if (fwd is not None and b is not None) else None
```

and start `evaluate` with `journal = normalize_journal(journal)`. Update the module docstring: fwd/excess are in the trade's direction (a short that falls is positive).

Confirm `simulate_trade`'s `realized_return` is already in the trade's direction for shorts (read it); if it is the raw price return, negate it for shorts in the row (and say so in the report).

`decay_by_horizon(outcomes, grid=GRID, by: str = "bucket")`: group by `by` and write the key under `by` instead of the hard-coded `"bucket"`.

In `scripts/update_ledger.py`:
- read `leads_by_bucket.parquet` (if present) → `journal_leads(..., source="legacy")`; read `lab_leads.parquet` (if present) → `journal_leads(..., source="lab")`; concatenate as `fresh` (neither present → print the existing message and return 1).
- `existing = normalize_journal(existing)`; dedupe key `["as_of", "ticker", "bucket", "setup", "direction", "source"]`.
- after `outcomes = evaluate(...)`: `outcomes["book"] = outcomes["source"] + ":b" + outcomes["bucket"].astype(int).astype(str) + ":" + outcomes["direction"]`; print `summarize(outcomes, by="book")` and `decay_by_horizon(outcomes, by="book")`, adjusting the print format (`book` is a string column, width 18) — keep the existing headings.

- [ ] **Step 4: Run tests**

Run: `.venv/bin/python -m pytest tests/test_ledger_lab.py tests/test_ledger.py tests/test_journal.py -v`
Expected: all PASS (fix any existing-test breakage caused only by the new columns, by updating column-list assertions — never by weakening behaviour checks; list any such edits in the report).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/ledger.py scripts/update_ledger.py tests/test_ledger_lab.py tests/test_ledger.py tests/test_journal.py
git commit -m "feat(ledger): journal lab leads with provenance; score shorts as shorts"
```

---

### Task 5: API — lab leads by bucket and side

**Files:**
- Create: `webapp/backend/lab_leads_service.py`
- Modify: `webapp/backend/app.py` (two routes next to `/api/leads/buckets`)
- Test: `webapp/backend/tests/test_lab_leads_service.py`

**Interfaces:**
- Produces:
  - `LabLeadsService(data_dir)` with
    - `buckets(side: str) -> list[dict]` — one entry per horizon in `H.HORIZONS` (all ids, including 0-1): `{id, name, label, style, lead_count, live_signals: [{name, family, t}], note}`; for buckets 2-7 with no live signal on that side, `note = "No validated signal yet"`; buckets 0-1 keep the horizon's own note.
    - `leads(bucket: int | None, side: str, top_n: int = 50) -> dict` — `{as_of, side, total, leads: [row], buckets: buckets(side), lab_version}`; each row has `signals` and `disagree` parsed from JSON into lists; NaN → null.
  - Routes: `GET /api/lab/buckets?side=short` → `{"buckets": ...}`; `GET /api/leads/lab?bucket=2&side=short&top_n=50` → `leads(...)`. `side` must be `long` or `short` (FastAPI `Literal["long", "short"]`, default `"short"`).
  - Live signals come from `data/lab/results.parquet` (via `barstore.lab.live.live_signals`); leads from `data/lab_leads.parquet`. Missing files → zero counts / empty leads, never an error.

- [ ] **Step 1: Write the failing tests**

```python
# webapp/backend/tests/test_lab_leads_service.py
import json
import os

import pandas as pd
from fastapi.testclient import TestClient

from barstore.lab.lab_leads import LAB_LEAD_COLUMNS
from lab_leads_service import LabLeadsService


def _seed(d):
    os.makedirs(os.path.join(d, "lab"), exist_ok=True)
    pd.DataFrame([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True]],
                 columns=["signal", "family", "column", "orientation", "bucket", "side", "t",
                          "passed"]).to_parquet(os.path.join(d, "lab", "results.parquet"))
    row = {c: None for c in LAB_LEAD_COLUMNS}
    row.update(as_of="2026-12-04", bucket=2, ticker="AAA", side="short", direction="short",
               strength=0.97, entry=100.0, stop=102.0, target=94.0, rr=3.0,
               signals=json.dumps([{"signal": "reversal_1d", "family": "price_volume",
                                    "percentile": 0.01}]),
               disagree=json.dumps([]), lab_version="2026-12-03:abcd1234", source="lab")
    pd.DataFrame([row], columns=LAB_LEAD_COLUMNS).to_parquet(
        os.path.join(d, "lab_leads.parquet"))


def test_buckets_report_live_signals_and_the_empty_state(tmp_path):
    _seed(str(tmp_path))
    b = {x["id"]: x for x in LabLeadsService(str(tmp_path)).buckets("short")}
    assert b[2]["lead_count"] == 1 and b[2]["live_signals"][0]["name"] == "reversal_1d"
    assert b[3]["lead_count"] == 0 and b[3]["note"] == "No validated signal yet"
    long_b = {x["id"]: x for x in LabLeadsService(str(tmp_path)).buckets("long")}
    assert long_b[2]["note"] == "No validated signal yet"


def test_leads_filter_by_bucket_and_side_and_parse_json(tmp_path):
    _seed(str(tmp_path))
    out = LabLeadsService(str(tmp_path)).leads(bucket=2, side="short")
    assert out["total"] == 1 and out["side"] == "short"
    lead = out["leads"][0]
    assert lead["signals"][0]["signal"] == "reversal_1d" and lead["disagree"] == []
    assert out["lab_version"] == "2026-12-03:abcd1234"
    assert LabLeadsService(str(tmp_path)).leads(bucket=2, side="long")["total"] == 0


def test_missing_files_are_empty_not_errors(tmp_path):
    s = LabLeadsService(str(tmp_path))
    assert s.leads(bucket=2, side="short")["total"] == 0
    assert all(b["lead_count"] == 0 for b in s.buckets("long"))


def test_routes(tmp_path, monkeypatch):
    _seed(str(tmp_path))
    monkeypatch.setenv("BARSTORE_DATA_DIR", str(tmp_path))
    import app as app_module
    client = TestClient(app_module.create_app() if hasattr(app_module, "create_app")
                        else app_module.app)
    r = client.get("/api/leads/lab", params={"bucket": 2, "side": "short"})
    assert r.status_code == 200 and r.json()["total"] == 1
    assert client.get("/api/lab/buckets", params={"side": "long"}).status_code == 200
    assert client.get("/api/leads/lab", params={"side": "sideways"}).status_code == 422
```

Before writing `test_routes`, read how existing backend tests build the app and point it at a data dir (e.g. `webapp/backend/tests/test_scoring_api.py`) and follow that pattern exactly; adjust only the app-construction lines.

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest webapp/backend/tests/test_lab_leads_service.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lab_leads_service'`

- [ ] **Step 3: Implement**

```python
# webapp/backend/lab_leads_service.py
"""Serves the nightly lab leads (data/lab_leads.parquet) by bucket and side.

Thin read layer, like BucketLeadsService: the leads are built by
scripts/precompute_lab_leads.py from the signals the lab validated. A bucket/side with
no live signal says so — the page must never imply a horizon has an edge it does not.
"""
from __future__ import annotations

import json
import math
import os

import pandas as pd

from barstore import horizons as H
from barstore.lab.live import live_signals
from barstore.lab.registry import BUCKET_HORIZONS

NO_SIGNAL = "No validated signal yet"


class LabLeadsService:
    def __init__(self, data_dir: str):
        self.leads_path = os.path.join(data_dir, "lab_leads.parquet")
        self.results_path = os.path.join(data_dir, "lab", "results.parquet")

    def _leads(self) -> pd.DataFrame:
        return pd.read_parquet(self.leads_path) if os.path.exists(self.leads_path) \
            else pd.DataFrame()

    def _live(self) -> dict:
        if not os.path.exists(self.results_path):
            return {}
        return live_signals(pd.read_parquet(self.results_path))

    @staticmethod
    def _clean(rec: dict) -> dict:
        out = {k: (None if isinstance(v, float) and not math.isfinite(v) else v)
               for k, v in rec.items()}
        for k in ("signals", "disagree"):
            out[k] = json.loads(out[k]) if out.get(k) else []
        return out

    def buckets(self, side: str) -> list[dict]:
        df = self._leads()
        live = self._live()
        counts = (df[df["side"] == side].groupby("bucket").size().to_dict()
                  if not df.empty else {})
        out = []
        for h in H.HORIZONS:
            sigs = live.get((h.id, side), [])
            note = h.note
            if h.id in BUCKET_HORIZONS and not sigs:
                note = NO_SIGNAL
            out.append({"id": h.id, "name": h.name, "label": h.label, "style": h.style,
                        "lead_count": int(counts.get(h.id, 0)),
                        "live_signals": [{"name": s.name, "family": s.family,
                                          "t": round(s.t, 2)} for s in sigs],
                        "note": note})
        return out

    def leads(self, bucket: int | None, side: str, top_n: int = 50) -> dict:
        df = self._leads()
        empty = {"as_of": None, "side": side, "total": 0, "leads": [],
                 "buckets": self.buckets(side), "lab_version": None}
        if df.empty:
            return empty
        sel = df[df["side"] == side]
        if bucket is not None:
            sel = sel[sel["bucket"] == bucket]
        total = len(sel)
        sel = sel.sort_values("strength", ascending=False).head(top_n)
        return {"as_of": str(df["as_of"].iloc[0]), "side": side, "total": int(total),
                "leads": [self._clean(r) for r in sel.to_dict("records")],
                "buckets": self.buckets(side),
                "lab_version": str(df["lab_version"].iloc[0])}
```

In `webapp/backend/app.py`, construct `lab_leads = LabLeadsService(data_dir)` where `bucket_leads` is constructed, and add after the `/api/leads/buckets` route:

```python
    @app.get("/api/lab/buckets")
    def lab_bucket_list(side: Literal["long", "short"] = "short"):
        """Horizon buckets with their live lab signals and lead counts for one side."""
        return {"buckets": lab_leads.buckets(side)}

    @app.get("/api/leads/lab")
    def leads_from_lab(bucket: int | None = None,
                       side: Literal["long", "short"] = "short", top_n: int = 50):
        """Nightly lab leads: built only from signals that passed the lab's bar."""
        return lab_leads.leads(bucket=bucket, side=side, top_n=top_n)
```

(import `Literal` from `typing` and `LabLeadsService` from `lab_leads_service`, following the file's import style).

- [ ] **Step 4: Run tests**

Run: `.venv/bin/python -m pytest webapp/backend/tests/test_lab_leads_service.py -v`
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add webapp/backend/lab_leads_service.py webapp/backend/app.py webapp/backend/tests/test_lab_leads_service.py
git commit -m "feat(api): lab leads and live signals by bucket and side"
```

---

### Task 6: Horizons page — Long/Short tabs from lab leads

**Files:**
- Modify: `webapp/frontend/src/lib/api.ts` (types + two calls)
- Modify: `webapp/frontend/src/pages/Horizons.tsx`

**Interfaces:**
- Consumes: Task 5 routes and shapes.
- Produces (api.ts):

```ts
export interface LabSignalRef { name: string; family: string; t: number }
export interface LabBucketInfo {
  id: number; name: string; label: string; style: string
  lead_count: number; live_signals: LabSignalRef[]; note: string
}
export interface LabSignalPct { signal: string; family: string; percentile: number }
export interface LabLead extends Omit<BucketLead, 'direction'> {
  direction: 'long' | 'short'
  side: 'long' | 'short'
  source: string
  lab_version: string
  hold_bars: number
  signals: LabSignalPct[]
  disagree: string[]
}
export interface LabLeadsResponse {
  as_of: string | null; side: 'long' | 'short'; total: number
  leads: LabLead[]; buckets: LabBucketInfo[]; lab_version: string | null
}
// in `api`:
labLeads: (p: { bucket?: number; side: 'long' | 'short'; top_n?: number }) =>
  get<LabLeadsResponse>(`/api/leads/lab${qs(p)}`),
labBuckets: (side: 'long' | 'short') =>
  get<{ buckets: LabBucketInfo[] }>(`/api/lab/buckets${qs({ side })}`),
```

(Use the file's existing `get`/`qs` helpers exactly as `bucketLeads` does — read lines ~530-560 first.)

Page behaviour:
- A two-tab switch above the bucket row: **Short** | **Long** (default Short, since that is where validated signals exist today). Tab label shows the side's total lead count across buckets.
- Bucket buttons come from `data.buckets` for the active side: name, label, and either `N leads` or `no signal` (dimmed) — a bucket with zero live signals shows `no signal`, one with signals but no leads today shows `0 leads`.
- Under the buttons, for the active bucket: if it has live signals, a one-line "Signals: reversal_1d (t 5.0) · earnings_surprise (t 4.3) …"; if not, a Card with the note ("No validated signal yet") and one sentence: "The signal lab has not found a signal that passes its out-of-sample bar for this holding period and side. Leads appear here automatically when one does."
- LeadCard for both sides: risk = |entry − stop|, reward = |target − entry|; direction badge red for short, green for long; the proportional risk/reward bar unchanged; below the levels, the contributing signals as small chips `reversal_1d 99th` (percentile shown as the ticker's standing on that signal — for shorts show `100 − percentile×100` rounded, labelled "short rank", so the chip reads as strength in the lead's direction); a `horizons disagree: b3 long` amber badge when `disagree` is non-empty; `holds ~{hold_bars} days` in the meta line; strength shown as score ×100.
- Footer line: `as of {as_of} · lab {lab_version} · {total} leads`.
- Bucket selection resets to the first bucket with live signals when the side changes (fallback bucket 3).

- [ ] **Step 1: Implement the api.ts types and calls**
- [ ] **Step 2: Rewrite Horizons.tsx to the behaviour above** (keep `rrTone`, `Card`, `PageHeader`, `Badge`, `Spinner`, `ErrorBanner`, `Empty` from the existing file; LeadCard takes `LabLead`).
- [ ] **Step 3: Build**

Run: `cd webapp/frontend && npm run build`
Expected: build succeeds with no TypeScript errors.

- [ ] **Step 4: Commit**

```bash
git add webapp/frontend/src/lib/api.ts webapp/frontend/src/pages/Horizons.tsx
git commit -m "feat(web): Horizons shows lab leads with Long/Short tabs"
```

---

### Task 7: Run on real data and check the page (controller-run)

Runs in the main checkout after merge; reads real data, no API calls.

- [ ] **Step 1:** `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_lab_leads.py` — expect short leads in buckets 2-4, none long; record runtime (target < 5 min) and counts.
- [ ] **Step 2:** `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_ledger.py` — journal gains lab rows with source=lab; the book table shows `lab:b2:short` etc.; legacy rows unchanged.
- [ ] **Step 3:** Start backend and frontend; open Horizons; check Short tab buckets 2-4 show leads with signal chips and mirrored levels; Long tab shows "No validated signal yet"; screenshot both.
- [ ] **Step 4:** Spot-check three short leads against the lab: their ret_1d/ret_5d should be among the day's largest gains, or a fresh earnings miss.
- [ ] **Step 5:** Record in docs/DECISIONS.md: "Lab leads live; legacy setups journaled only" with the date, lab_version and first counts.
