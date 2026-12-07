"""Persist a lab run, record every status change, and write a readable summary."""
from __future__ import annotations

import os

import pandas as pd

_LOG_COLS = ["signal", "bucket", "side", "old", "new", "run_date", "t", "reasons"]


def _status(df: pd.DataFrame) -> pd.Series:
    return df["passed"].map(lambda p: "validated" if p else "candidate")


def save_run(results: pd.DataFrame, lab_dir: str, run_date: str) -> str:
    os.makedirs(os.path.join(lab_dir, "runs"), exist_ok=True)
    latest = os.path.join(lab_dir, "results.parquet")
    results.to_parquet(latest, index=False)
    results.to_parquet(os.path.join(lab_dir, "runs", f"{run_date}.parquet"), index=False)
    return latest


def status_changes(prev: pd.DataFrame | None, cur: pd.DataFrame, run_date: str) -> pd.DataFrame:
    key = ["signal", "bucket", "side"]
    now = cur[key + ["t", "reasons"]].assign(new=_status(cur))
    if prev is None or prev.empty:
        now["old"] = "none"
    else:
        before = prev[key].assign(old=_status(prev))
        now = now.merge(before, on=key, how="left")
        now["old"] = now["old"].fillna("none")
    changed = now[(now["old"] != now["new"]) & ~((now["old"] == "none") & (now["new"] == "candidate"))]
    return changed.assign(run_date=run_date)[_LOG_COLS].reset_index(drop=True)


def append_status_log(changes: pd.DataFrame, lab_dir: str) -> int:
    if changes.empty:
        return 0
    os.makedirs(lab_dir, exist_ok=True)
    path = os.path.join(lab_dir, "status_log.parquet")
    log = pd.concat([pd.read_parquet(path), changes], ignore_index=True) \
        if os.path.exists(path) else changes
    log.to_parquet(path, index=False)
    return len(changes)


def _pct(x) -> str:
    return "—" if x is None or x != x else f"{x * 100:+.2f}%"


def render_summary(results: pd.DataFrame, run_date: str, meta: dict) -> str:
    lines = [f"# Signal lab run {run_date}", "",
             f"{meta.get('tests', len(results))} tests (signal x bucket x side) over "
             f"{meta.get('dates', '?')} dates, {meta.get('years', '?')} years, "
             f"{meta.get('tickers', '?')} tickers ({meta.get('universe', 'All stocks')}). Pass bar: t >= 3, >= 4/5 periods, "
             "positive in up and down markets, not redundant.", ""]
    passed = results[results["passed"]]
    lines.append(f"**{len(passed)} passed.**")
    lines.append("")
    for bucket in sorted(results["bucket"].dropna().unique()):
        lines.append(f"## Bucket {int(bucket)}")
        for side in ("long", "short"):
            p = passed[(passed["bucket"] == bucket) & (passed["side"] == side)] \
                .sort_values("t", ascending=False)
            if p.empty:
                lines.append(f"- {side}: no validated signal")
                continue
            lines.append(f"- {side}:")
            for r in p.itertuples():
                lines.append(f"  - `{r.signal}` ({r.family}) t {r.t:.2f}, mean {_pct(r.mean)} "
                             f"per trade vs average stock, {_pct(getattr(r, 'mean_vs_spy', None))} vs SPY, "
                             f"{r.positive_periods}/5 periods, "
                             f"up {_pct(r.up_mean)} / down {_pct(r.down_mean)}")
        lines.append("")
    near = results[~results["passed"] & (results["t"] >= 2.0)].sort_values("t", ascending=False)
    lines.append("## Near misses (t >= 2, failed another test)")
    if near.empty:
        lines.append("none")
    for r in near.head(15).itertuples():
        lines.append(f"- `{r.signal}` bucket {r.bucket} {r.side}: t {r.t:.2f} — {r.reasons}")
    return "\n".join(lines) + "\n"
