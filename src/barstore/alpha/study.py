"""The results of the Phase 6 studies as they are kept with the code (study.json, written by scripts/ship_phase6.py)."""
from __future__ import annotations

import functools
import json
from dataclasses import asdict
from pathlib import Path

from barstore.alpha import board as B, engines as E


@functools.lru_cache(maxsize=1)
def shipped() -> dict:
    f = Path(__file__).with_name("study.json")
    return json.loads(f.read_text()) if f.exists() else {}


def lab(backlog) -> dict:
    """What the research page shows. Everything but the weights."""
    s = shipped()
    if not s:
        return {"available": False}
    return {"available": True, **{k: v for k, v in s.items() if k not in ("weights", "inputs")}, "engines": {k: {"name": e.name, "idea": e.idea, "h": e.horizon, "facts": list(e.inputs.values()), "fails": e.fails} for k, e in E.ENGINES.items()},
            "kinds": {k: {"name": v[0], "why": v[2]} for k, v in B.KINDS.items()}, "backlog": [asdict(x) for x in backlog]}
