"""Which signals are live for each bucket and side, and a version stamp for that set.

Spec section 2: "A validated signal goes live automatically." Phase 3 reads the lab's
latest results; Phase 4 adds demotion on live performance. The version stamp goes on
every journaled lab lead, so a change in results can be traced to a change in the set.
"""
from __future__ import annotations

import hashlib
import os
import re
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
    passed = results[results["passed"].eq(True)].sort_values("t", ascending=False)
    for r in passed.itertuples(index=False):
        key = (int(r.bucket), str(r.side))
        if key in out:
            out[key].append(LiveSignal(str(r.signal), str(r.family), str(r.column),
                                       int(r.orientation), float(r.t)))
    return out


def lab_version(results: pd.DataFrame, run_date: str) -> str:
    passed = results[results["passed"].eq(True)]
    keys = sorted(f"{r.signal}|{int(r.bucket)}|{r.side}" for r in passed.itertuples(index=False))
    digest = hashlib.sha1("\n".join(keys).encode()).hexdigest()[:8]
    return f"{run_date}:{digest}"


def latest_run_date(lab_dir: str) -> str:
    runs = os.path.join(lab_dir, "runs")
    if not os.path.isdir(runs):
        return "unknown"
    # the weekly lab's own runs only (<date>.md), not tagged side studies (<date>_long.md)
    stems = sorted(f[:-3] for f in os.listdir(runs) if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", f))
    return stems[-1] if stems else "unknown"
