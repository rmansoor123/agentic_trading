"""What a signal is, and the horizon each bucket is judged at.

A signal reads one panel column and declares, from economics and before any test, which
way it should work: orientation +1 means a higher value should outperform, -1 that it
should underperform. Orientation is never fitted. A metric whose direction is genuinely
ambiguous (RSI: momentum or reversal?) is registered twice, once each way, and both count
as tests — that is what the t >= 3 bar pays for.
"""
from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("price_volume", "earnings", "insider", "lottery", "liquidity", "sentiment",
            "relative", "leaders", "short_interest", "combo")
SIDES = ("long", "short")

# bucket -> (main horizon, robustness horizons), in trading sessions
BUCKET_HORIZONS: dict[int, tuple[int, tuple[int, ...]]] = {
    2: (2, (1, 3)),
    3: (5, (3, 10)),
    4: (21, (10, 30)),
    5: (63, (42, 90)),
    6: (126, (90, 180)),
    7: (252, (180,)),
}
ALL_HORIZONS: tuple[int, ...] = tuple(sorted(
    {h for main, rob in BUCKET_HORIZONS.values() for h in (main, *rob)}))


@dataclass(frozen=True)
class Signal:
    name: str
    family: str
    orientation: int
    column: str
    rationale: str

    def __post_init__(self):
        if self.orientation not in (1, -1):
            raise ValueError(f"{self.name}: orientation must be +1 or -1")
        if self.family not in FAMILIES:
            raise ValueError(f"{self.name}: unknown family {self.family!r}")


class Registry:
    def __init__(self):
        self._signals: dict[str, Signal] = {}

    def register(self, sig: Signal) -> Signal:
        if sig.name in self._signals:
            raise ValueError(f"duplicate signal {sig.name!r}")
        self._signals[sig.name] = sig
        return sig

    def get(self, name: str) -> Signal:
        return self._signals[name]

    def all(self) -> list[Signal]:
        return list(self._signals.values())

    def columns(self) -> list[str]:
        return sorted({s.column for s in self._signals.values()})

    def __len__(self) -> int:
        return len(self._signals)
