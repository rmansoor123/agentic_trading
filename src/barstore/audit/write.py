"""The files of one snapshot. Nothing here reads the app or changes data: it takes what was fetched and writes a new folder, never an old one."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from barstore.audit import clean as CL

CAPTURED, EMPTY, FAILED = "captured", "empty", "failed"
ROWS, DEEP = 25, 4
FILES = ("README.md", "manifest.json", "platform_summary.md", "platform_output_complete.md", "opportunity_registry.jsonl", "strategy_evidence.json", "market_context.json", "data_quality.json", "portfolio_summary.json", "opportunity_outcomes.json")


def slug(*parts) -> str:
    return re.sub(r"[^a-z0-9]+", "-", " ".join(str(p) for p in parts if p).lower()).strip("-") or "today"


def state(answers: dict) -> tuple[str, str]:
    """(state, why) of a page from its answers {address: {"data": ..} or {"error": ..}}."""
    bad = [f"{a}: {r['error']}" for a, r in answers.items() if "error" in r and not r.get("refused")]
    if bad:
        return FAILED, "; ".join(bad)
    off = [f"{a}: {r['error']}" if "error" in r else a for a, r in answers.items() if "error" in r or r["data"] in ([], {}, None) or isinstance(r["data"], dict) and r["data"].get("available") is False]
    return (EMPTY, "nothing to show: " + ", ".join(off)) if len(off) == len(answers) else (CAPTURED, "nothing to show in part: " + ", ".join(off) if off else "")


def part(data, keys):
    return data if keys is None or not isinstance(data, dict) else {k: data[k] for k in keys if k in data}


def stamps(x) -> dict:
    """The times and versions a page's data carries, from its top two levels."""
    want, out = ("as_of", "trade_date", "updated", "generated_at", "today", "last_session", "recorded_at", "checked_at", "made", "version", "engine", "lab_version", "code_version"), {}
    for k, v in (x.items() if isinstance(x, dict) else ()):
        if k in want and not isinstance(v, (dict, list)):
            out[k] = v
        elif isinstance(v, dict):
            out |= {f"{k}.{a}": b for a, b in v.items() if a in want and not isinstance(b, (dict, list))}
    return out


def cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:.4g}" if abs(v) < 1000 else f"{v:,.0f}"
    if isinstance(v, (dict, list)):
        if isinstance(v, dict) and "series_points" in v:
            return f"{v['series_points']} points, {cell(v['first'])} to {cell(v['last'])}"
        t = "; ".join(cell(i) for i in v[:6]) + (f" and {len(v) - 6} more" if len(v) > 6 else "") if isinstance(v, list) else "; ".join(f"{k}: {cell(i)}" for k, i in list(v.items())[:6])
        return t[:400]
    return str(v).replace("|", "/").replace("\n", " ")[:400]


def _table(rows: list[dict]) -> list[str]:
    cols = list(dict.fromkeys(k for r in rows[:ROWS] for k, v in r.items() if v not in (None, [], {})))[:14]
    if not cols:
        return ["(rows without values)"]
    return ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols), *("| " + " | ".join(cell(r.get(c)) for c in cols) + " |" for r in rows[:ROWS])]


def words(x, title: str = "", depth: int = 0) -> list[str]:
    """Any answer as text: single values as a list, rows as a table (the first ROWS, with the whole count)."""
    out, head = [], (["", f"{'#' * min(4 + depth, 6)} {title}"] if title else [])
    if isinstance(x, dict):
        if "series_points" in x:
            return [f"- {title}: {cell(x)}"]
        flat = {k: v for k, v in x.items() if not isinstance(v, (dict, list)) or isinstance(v, dict) and ("series_points" in v or not v) or isinstance(v, list) and all(not isinstance(i, (dict, list)) for i in v)}
        out += [f"- {k}: {cell(v) or 'none'}" for k, v in flat.items()]
        rest = {k: v for k, v in x.items() if k not in flat}
        if rest and len(rest) == len(x) and len(x) > 6 and all(isinstance(v, dict) for v in rest.values()):
            rows = [{"key": k, **{a: b for a, b in v.items()}} for k, v in rest.items()]
            return [*head, *_table(rows), *([f"", f"{len(rows) - ROWS} more rows are in the JSON file."] if len(rows) > ROWS else [])]
        for k, v in rest.items():
            out += words(v, str(k), depth + 1) if depth < DEEP else [f"- {k}: {cell(v)}"]
    elif isinstance(x, list):
        if not x:
            out.append("(empty)")
        elif all(isinstance(r, dict) for r in x):
            out += [f"{len(x)} rows" + (f", the first {ROWS}:" if len(x) > ROWS else ":"), "", *_table(x)]
        else:
            out += [f"- {cell(v)}" for v in x[:ROWS]]
    else:
        out.append(cell(x) or "none")
    return [*head, *out]


def tables(x, name: str = "") -> dict[str, list[dict]]:
    """Every list of rows in an answer, by its place in it."""
    out = {}
    if isinstance(x, list) and len(x) >= 2 and all(isinstance(r, dict) for r in x):
        out[name or "rows"] = x
    elif isinstance(x, dict) and name.count(".") < 3:
        for k, v in x.items():
            out |= tables(v, f"{name}.{k}" if name else str(k))
    return out


def as_csv(rows: list[dict]) -> str:
    cols = list(dict.fromkeys(k for r in rows for k, v in r.items() if not isinstance(v, (dict, list)) or isinstance(v, list) and all(not isinstance(i, (dict, list)) for i in v)))
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow(cols)
    for r in rows:
        w.writerow([json.dumps(v) if isinstance(v := r.get(c), (list, dict)) else v for c in cols])
    return f.getvalue()


def place(target, date: str, snapshot: str) -> Path:
    """A new folder. One that is there is never written again."""
    d = Path(target) / date / snapshot
    if d.exists():
        raise FileExistsError(f"{d} is there already; a snapshot is never changed")
    tmp = d.with_name("." + d.name + ".part")
    if tmp.exists():
        raise FileExistsError(f"another export is writing {tmp}")
    (tmp / "module_outputs").mkdir(parents=True)
    (tmp / "tables").mkdir()
    return tmp


def dump(path: Path, x) -> None:
    path.write_text(json.dumps(x, indent=1, default=str, allow_nan=False) + "\n")


def marks(folder: Path) -> dict[str, dict]:
    return {str(f.relative_to(folder)): {"bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in sorted(folder.rglob("*")) if f.is_file() and f.name != "manifest.json"}
