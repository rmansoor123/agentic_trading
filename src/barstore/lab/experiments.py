"""Every test ever run, failures included: docs/research/experiments.jsonl, one line each, only ever added to. It answers two questions: how many rules were tried, and which years has a rule already seen."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

FILE = Path(__file__).resolve().parents[3] / "docs/research/experiments.jsonl"
UNSEEN = ("2003-01-01", "2013-12-31")                 # kept back: a rule may be tried on these years once, after everything about it is fixed. What trades after 2026-12-31 is unseen by every rule.
NEEDED = ("date", "what", "rules", "count", "from", "to", "outcome")


def read(file: Path = FILE) -> list[dict]:
    return [json.loads(x) for x in file.read_text().splitlines() if x.strip()] if file.exists() else []


def tried(rows: list[dict]) -> int:
    """How many different rule versions have been measured."""
    return sum(x["count"] for x in rows if not x.get("repeat"))


def looked(rows: list[dict], rule: str, start: str = UNSEEN[0], end: str = UNSEEN[1]) -> list[dict]:
    """The earlier looks of one rule at a period."""
    return [x for x in rows if rule in x["rules"] and x["from"] <= end and x["to"] >= start]


def add(row: dict, file: Path = FILE) -> dict:
    """Write one test down. A second look at the kept-back years is refused: what comes out of it proves nothing."""
    if missing := [k for k in NEEDED if row.get(k) in (None, "")]:
        raise ValueError(f"missing: {missing}")
    rows = read(file)
    if not row.get("repeat"):
        for rule in row["rules"]:
            if row["from"] <= UNSEEN[1] and looked(rows, rule):
                raise ValueError(f"{rule} has already been tried on {UNSEEN[0][:4]} to {UNSEEN[1][:4]}")
    row = {**row, "written": dt.datetime.now().isoformat(timespec="seconds")}
    with open(file, "a") as f:
        f.write(json.dumps(row) + "\n")
    return row
