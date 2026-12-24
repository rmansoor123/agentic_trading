# scripts/live_stream.py
"""Start or stop the Live page's market-hours stream on the running web app.

    .venv/bin/python scripts/live_stream.py start | stop

launchd com.agentictrading.livestream: start weekdays 6:20 AM PT (before the 9:30 ET open,
so the opening-range and VWAP alerts arm), stop 1:10 PM PT (after the close). Waits for the
web app (com.agentictrading.web) to answer. Calls only this machine's own API.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from barstore import job_status                             # noqa: E402
from barstore.market_calendar import ET                      # noqa: E402

BASE = f"http://127.0.0.1:{os.environ.get('WEB_PORT', '8001')}/api/intraday"


def call(path: str, body: dict | None = None, timeout: float = 30) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}/{path}", data=data, method="POST" if data or path != "status" else "GET",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_for_app(tries: int = 30, pause: float = 10) -> bool:
    for _ in range(tries):
        try:
            call("status")
            return True
        except OSError:
            time.sleep(pause)
    return False


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("start", "stop"):
        print(__doc__)
        return 2
    if not wait_for_app():
        print(f"{time.strftime('%F %T')} web app not answering on {BASE} — nothing done")
        return 1
    s = call("start", {"source": "live"}) if cmd == "start" else call("stop", {})
    if cmd == "start":
        now = datetime.now(ET)
        job_status.record(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), "live_stream",
                          {"day": now.date().isoformat(), "running": bool(s.get("running")),
                           "started_at": now.isoformat(timespec="seconds")})
    print(f"{time.strftime('%F %T')} {cmd}: running={s.get('running')} source={s.get('source')} "
          f"names={len(s.get('watchlist') or [])} market={s.get('market_state')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
