"""Pydantic request models for the API (typed, validated input)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class BacktestRequest(BaseModel):
    strategy: str
    params: dict = Field(default_factory=dict)
    top_n: int = Field(default=3, ge=1, le=10)
    start: str
    end: str
    account_value: float = Field(default=100000.0, gt=0)
    commission_bps: float = Field(default=5.0, ge=0)
