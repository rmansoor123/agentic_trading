"""The versions a forward record was made with. A result belongs to exactly these; records of other versions are kept and shown, but never counted together (Phase 8.1).
Raise a number when a change can alter what is found, ranked, filled, sized or paid. tests/test_versions.py fails when one of the files changes, so that nobody forgets to decide: raise the number, or state that nothing changed by setting only the new mark."""
from __future__ import annotations

import hashlib
from pathlib import Path

NOW = {"features": 1, "model": 2, "ranking": 2, "execution": 1, "sizing": 2, "costs": 1, "benchmark": "SPY", "data": 2}
FILES = {"features": ("alpha/engines.py", "alpha/board.py", "trade/qualify.py", "intel/lifecycle.py", "opportunity/features.py"), "model": ("alpha/fusion.py", "alpha/study.json", "quant/model.py"), "ranking": ("alpha/rank.py",), "execution": ("trade/follow.py", "trade/rules.py", "trade/world.py"),
         "sizing": ("trade/ledger.py", "trade/portfolio.py"), "costs": ("lab/execution.py",), "data": ("lab/doubts.py", "system/detectors.py")}
MARKS = {"features": "b3dfd6f86bb1", "model": "5555a9c97cf7", "ranking": "3fe3d2801001", "execution": "fbc958fe7146", "sizing": "58bd9bd78e72", "costs": "aa2d4ad6988c", "data": "6904f0f781e0"}


def mark(part: str) -> str:
    root = Path(__file__).resolve().parents[1]
    return hashlib.sha256(b"".join((root / f).read_bytes() for f in FILES[part])).hexdigest()[:12]


def text() -> str:
    """One word for a record. The strategy's own name adds category, side, holding time, plan and size."""
    return ".".join(f"{k}-{v}" for k, v in NOW.items())
