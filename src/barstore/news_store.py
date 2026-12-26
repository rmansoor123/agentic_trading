"""Every headline the app collects, kept for good: data/news/<YYYY-MM>.jsonl, one line a headline.

seen_at (when we first had it, UTC), at (when published), source, title, link, tags (where it came from:
market, world, sector:Energy, stock:ORCL) and, for stock news, symbols and polarity (the vendor's score,
-1 to 1). A changed title is a new line; the same headline arriving under a new tag adds a line with only
that tag, which `load` joins. To purge, delete a month's file.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import json
import logging
import os

import pandas as pd

log = logging.getLogger(__name__)
COLUMNS = ["seen_at", "at", "source", "title", "link", "tags", "symbols", "polarity"]


def folder(data_dir: str) -> str:
    return os.path.join(data_dir, "news")


def _read(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:                       # a line cut short by a crash
                continue
    return out


def save(data_dir: str, rows: list[dict], now: dt.datetime | None = None) -> int:
    """Append what is new; returns how many lines. Rows need title, link, at, source and tags.
    Safe when several jobs save at once."""
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    os.makedirs(folder(data_dir), exist_ok=True)
    month, before = now.strftime("%Y-%m"), (now.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    path = os.path.join(folder(data_dir), f"{month}.jsonl")
    with open(os.path.join(folder(data_dir), ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        known: dict[tuple, set] = {}
        for r in _read(os.path.join(folder(data_dir), f"{before}.jsonl")) + _read(path):
            known.setdefault((r["link"], r["title"]), set()).update(r["tags"])
        lines = []
        for r in rows:
            had = known.setdefault((r["link"], r["title"]), set())
            tags = sorted(set(r["tags"]) - had)
            if tags:
                had.update(tags)
                lines.append(json.dumps({"seen_at": now.isoformat(timespec="seconds"), **{k: r[k] for k in COLUMNS[1:] if r.get(k) is not None}, "tags": tags}, ensure_ascii=False))
        if lines:
            cut = os.path.exists(path) and os.path.getsize(path) > 0 and not _ends_clean(path)
            with open(path, "a", encoding="utf-8") as f:
                f.write(("\n" if cut else "") + "\n".join(lines) + "\n")
    return len(lines)


def _ends_clean(path: str) -> bool:
    with open(path, "rb") as f:
        f.seek(-1, os.SEEK_END)
        return f.read(1) == b"\n"


def stock_sink(data_dir: str):
    """For EODHDAdapter.news_sink: keeps every stock article a job asks for. Never fails the job."""
    def sink(ticker: str, articles: list[dict]) -> None:
        try:
            save(data_dir, [{"at": a["date"], "source": "EODHD", "title": a["title"], "link": a["link"], "tags": [f"stock:{ticker}"],
                             "symbols": a.get("symbols"), "polarity": a.get("polarity")} for a in articles])
        except Exception as e:                       # noqa: BLE001
            log.warning("headlines not saved: %s", type(e).__name__)
    return sink


def load(data_dir: str, since: str = "", until: str = "9999") -> pd.DataFrame:
    """Headlines first seen between two dates (inclusive), one row each with all its tags."""
    names = sorted(n for n in os.listdir(folder(data_dir)) if n.endswith(".jsonl")) if os.path.isdir(folder(data_dir)) else []
    rows = [r for n in names if since[:7] <= n[:7] <= until[:7] for r in _read(os.path.join(folder(data_dir), n))]
    d = pd.DataFrame(rows, columns=COLUMNS)
    d = d[(d["seen_at"] >= since) & (d["seen_at"].str[:10] <= until)]
    if d.empty:
        return d
    d = d.sort_values("seen_at", kind="stable")
    g = d.groupby(["link", "title"], sort=False)
    out = g.first()
    out["tags"] = g["tags"].agg(lambda s: sorted({t for x in s for t in x}))
    return out.reset_index()[COLUMNS]
