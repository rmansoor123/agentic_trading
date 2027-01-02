"""What a study was made of, so that it can be made again: fingerprints of the files it read and of our code, versions of the packages, its settings. Two runs with the same manifest must give the same bytes; that they do shows the run can be repeated, not that its method is right."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def digest(f: Path) -> str:
    with open(f, "rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()[:16]


def files(paths) -> dict[str, str]:
    out = {}
    for p in map(Path, paths):
        for f in sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]:
            out[f"{p.name}/{f.relative_to(p)}" if p.is_dir() else f.name] = digest(f)
    return out


def make(inputs, settings: dict, seeds: dict | None = None) -> dict:
    import numpy
    import pandas
    import pyarrow
    code = {str(f.relative_to(ROOT)): digest(f) for f in sorted({Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)}) if f.is_relative_to(ROOT)}        # our code that this study loaded
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"inputs": files(inputs), "modules": code, "code": hashlib.sha256(json.dumps(code, sort_keys=True).encode()).hexdigest()[:16], "commit": git("rev-parse", "HEAD"), "changed_since": bool(git("status", "--porcelain", "--", "src", "scripts")), "python": sys.version.split()[0], "machine": platform.machine(),
            "packages": {m.__name__: m.__version__ for m in (numpy, pandas, pyarrow)}, "settings": settings, "seeds": seeds or {}}
