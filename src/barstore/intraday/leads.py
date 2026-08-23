"""Intraday Lead + a permanent parquet journal (the audit / accuracy record)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import pandas as pd

_COLS = ["ticker", "ts", "signal", "direction", "price", "detail", "snapshot_json"]


@dataclass
class Lead:
    ticker: str
    ts: float
    signal: str
    direction: str
    price: float
    detail: str
    snapshot: dict = field(default_factory=dict)

    def to_row(self) -> dict:
        return {"ticker": self.ticker, "ts": self.ts, "signal": self.signal,
                "direction": self.direction, "price": self.price, "detail": self.detail,
                "snapshot_json": json.dumps(self.snapshot)}


class IntradayLeadJournal:
    """Append-only parquet log of fired intraday leads. Never purged."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> pd.DataFrame:
        if not os.path.exists(self.path):
            return pd.DataFrame(columns=_COLS)
        return pd.read_parquet(self.path)

    def append(self, lead: Lead) -> None:
        existing = self.load()
        row = pd.DataFrame([lead.to_row()], columns=_COLS)
        combined = pd.concat([existing, row], ignore_index=True) if not existing.empty else row
        combined.to_parquet(self.path, index=False)
