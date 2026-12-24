"""EODHD daily API-call budget guard.

The nightly jobs (end-of-day download, ~30k calls of news sentiment) must never be
starved by the daytime poller or a research backfill. Before spending, a caller asks
the vendor how many calls today has used (`/api/user`, which is not itself metered) and
backs off: slower above `slow_at`, stops above `stop_at`.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import requests

from ..redact import hide_tokens

USER_URL = "https://eodhd.com/api/user"


class Pace(str, Enum):
    NORMAL = "normal"
    SLOW = "slow"
    STOP = "stop"


@dataclass(frozen=True)
class BudgetGuard:
    slow_at: int = 55_000
    stop_at: int = 65_000

    def pace(self, used: int) -> Pace:
        if used >= self.stop_at:
            return Pace.STOP
        if used >= self.slow_at:
            return Pace.SLOW
        return Pace.NORMAL

    def can_spend(self, used: int, cost: int) -> bool:
        """Whether spending `cost` more keeps today under the stop line."""
        return used + cost < self.stop_at

    @classmethod
    def from_config(cls, cfg: dict | None) -> "BudgetGuard":
        cfg = cfg or {}
        return cls(slow_at=int(cfg.get("budget_slow_at", 55_000)),
                   stop_at=int(cfg.get("budget_stop_at", 65_000)))


def api_usage(token: str, session=None, timeout: float = 20) -> dict:
    """{'used': int, 'limit': int} for today, from the vendor's own counter."""
    get = (session or requests).get
    with hide_tokens():
        r = get(USER_URL, params={"api_token": token, "fmt": "json"}, timeout=timeout)
        r.raise_for_status()
    j = r.json()
    return {"used": int(j.get("apiRequests") or 0),
            "limit": int(j.get("dailyRateLimit") or 0),
            "date": j.get("apiRequestsDate")}
