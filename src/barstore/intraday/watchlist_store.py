"""The user's live watchlist — persisted, editable, capped at the socket's symbol limit.

Two files. `config/live_watchlist.json` (tracked in git) is the seed: the list the user
chose. The working copy lives in the data directory (`<data>/live_watchlist.json`) and
is what the Live page edits, so an edit survives a restart without rewriting a tracked
file. The working copy is created from the seed the first time it is read.

The cap is EODHD's real-time limit: 50 symbol subscriptions per API token across all
open sockets (trades channel only). An add that would exceed it is refused outright
rather than silently truncated.
"""
from __future__ import annotations

import json
import os
import tempfile

DEFAULT_CAP = 50
DEFAULT_GROUP = "stocks"


class WatchlistFull(ValueError):
    """Adding these symbols would exceed the live-feed cap."""


def _clean(t: str) -> str:
    return str(t).strip().upper()


class WatchlistStore:
    def __init__(self, path: str, seed_path: str | None = None, cap: int = DEFAULT_CAP):
        self.path = path
        self.seed_path = seed_path
        self.cap = cap

    # ---- io ------------------------------------------------------------------
    def _read(self, path: str | None) -> list[dict] | None:
        if not path or not os.path.exists(path):
            return None
        try:
            raw = json.load(open(path))
        except (OSError, ValueError):
            return None
        items = raw.get("symbols", []) if isinstance(raw, dict) else raw
        out, seen = [], set()
        for it in items:
            if isinstance(it, str):
                it = {"ticker": it}
            t = _clean(it.get("ticker", ""))
            if t and t not in seen:
                seen.add(t)
                out.append({"ticker": t, "group": it.get("group") or DEFAULT_GROUP})
        return out

    def _write(self, items: list[dict]) -> None:
        d = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump({"cap": self.cap, "symbols": items}, f, indent=1)
        os.chmod(tmp, 0o644)
        os.replace(tmp, self.path)              # atomic: a crash never leaves half a file

    # ---- api -----------------------------------------------------------------
    def items(self) -> list[dict]:
        """The working list, or the tracked seed until the first edit. Empty when neither
        exists — the caller then falls back to the liquidity seed."""
        cur = self._read(self.path)
        if cur is not None:
            return cur
        # The seed is only copied to the working file on the first edit, so reading never
        # writes (a page view or a test must not create files in the data directory).
        return (self._read(self.seed_path) or [])[: self.cap]

    def tickers(self) -> list[str]:
        return [it["ticker"] for it in self.items()]

    def add(self, tickers: list[str], group: str = DEFAULT_GROUP) -> list[str]:
        """Append new symbols (duplicates ignored). All-or-nothing against the cap."""
        items = self.items()
        have = {it["ticker"] for it in items}
        new = []
        for t in map(_clean, tickers or []):
            if t and t not in have and t not in new:
                new.append(t)
        if len(items) + len(new) > self.cap:
            raise WatchlistFull(
                f"live watchlist is capped at {self.cap} symbols (EODHD real-time limit); "
                f"{len(items)} used, cannot add {len(new)} more")
        if new:
            items += [{"ticker": t, "group": group} for t in new]
            self._write(items)
        return new

    def remove(self, tickers: list[str]) -> list[str]:
        drop = {_clean(t) for t in tickers or []}
        items = self.items()
        gone = [it["ticker"] for it in items if it["ticker"] in drop]
        if gone:
            self._write([it for it in items if it["ticker"] not in drop])
        return gone
