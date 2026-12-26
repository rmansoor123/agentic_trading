# scripts/collect_news.py
"""Save every headline in the market, world and sector feeds -> data/news/ (barstore.news_store).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/collect_news.py

launchd com.agentictrading.news, every 30 minutes, day and night while the Mac is awake: the feeds only
hold their newest 10 to 30 stories. Needs no keys and makes no paid calls.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from barstore import job_status, market_news as N, news_store     # noqa: E402
from barstore.macro import industry as I, world as G              # noqa: E402

log = logging.getLogger("news")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def feeds() -> dict[tuple[str, str], list[str]]:
    """{(source, address): tags}, each feed once."""
    out: dict[tuple[str, str], list[str]] = {}
    for tag, group in [("market", N.FEEDS), ("world", G.FEEDS), *((f"sector:{s}", f) for s, f in I.FEEDS.items())]:
        for feed in group:
            out.setdefault(feed, []).append(tag)
    return out


def run(data_dir: str, get=N._get, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    f = feeds()
    with ThreadPoolExecutor(5) as ex:
        got = list(ex.map(get, f))
    rows: dict[tuple, dict] = {}
    for tags, articles in zip(f.values(), got):
        for a in articles or []:
            r = rows.setdefault((a["link"], a["title"]), {**a, "tags": set()})
            r["tags"].update(tags)
    new = news_store.save(data_dir, list(rows.values()), now)
    out = {"finished_at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"), "new": new, "answered": sum(g is not None for g in got), "feeds": len(f),
           "silent": [u for (_, u), g in zip(f, got) if g is None]}
    job_status.record(data_dir, "news", out)
    log.info("%d new headlines from %d of %d feeds", new, out["answered"], len(f))
    return out


if __name__ == "__main__":
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    sys.exit(0 if run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))["answered"] else 1)
