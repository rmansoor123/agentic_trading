# scripts/schwab_auth.py
"""Schwab login for READ-ONLY market data (spec 2026-12-19-flow-sources-design.md §1).

    .venv/bin/python scripts/schwab_auth.py login    # once, then every 7 days
    .venv/bin/python scripts/schwab_auth.py status   # days left on the login

`login` prints a Schwab URL; open it, log in and approve, then paste the full address the
browser lands on (https://127.0.0.1/?code=... — the page itself will not load, that is
expected). Only a token for market data is stored (data/schwab/token.json, owner-only).
"""
from __future__ import annotations

import os
import sys

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.schwab import client as S                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    creds = S.Credentials.from_env()
    store = S.TokenStore(data_dir)
    if cmd == "login":
        print("Open this URL, log in to Schwab and approve:\n\n  " + S.authorize_url(creds) + "\n")
        redirected = input("Paste the full URL your browser landed on: ")
        tok = S.exchange_code(requests.Session(), creds, S.code_from_redirect(redirected))
        store.save(tok)
        print("Saved. Market-data access works for 7 days; run login again before then.")
        return 0
    days = S.MarketData(creds, store).refresh_days_left()
    if days is None:
        print("not logged in — run: scripts/schwab_auth.py login")
        return 1
    print(f"Schwab login valid for {days:.1f} more days" if days > 0 else "Schwab login expired — run login")
    return 0 if days > 1 else 1


if __name__ == "__main__":
    sys.exit(main())
