"""Ten engines for later: what each would ask, what it would read, what is missing. Interfaces only, nothing here runs. Every engine, built or planned, answers as alpha/engines.py does: a place for direction and for movement, the share of its
facts that are known, sessions in a row, change over five sessions; sessions x stocks, known at the close."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np


class Answers(Protocol):
    """What fusion.py, board.py and the forward test expect of an engine."""

    def __call__(self, D, base: dict) -> dict[str, np.ndarray]:
        """{"dir", "move", "cover", "run", "gain"}: see engines.OUT."""
        ...


@dataclass(frozen=True)
class Planned:
    name: str
    asks: str
    reads: tuple
    have: str                                           # what is already collected
    missing: str                                        # what would have to be bought, collected or proven first


BACKLOG = (
    Planned("Accumulation and distribution", "Is someone buying or selling quietly?", ("daily bars", "off-exchange volume", "short volume"), "All three; off-exchange and short volume from mid-2026", "A history of off-exchange volume"),
    Planned("Change points", "Did the way a stock moves change, and when?", ("daily bars",), "All of it", "A rule fixed in advance for how sure is sure enough"),
    Planned("Fundamental acceleration", "Is growth itself speeding up?", ("quarterly statements", "filing days"), "Statements with filing days", "Filing days for dead companies: about 14,400 calls, offered, not approved"),
    Planned("Reversal and exhaustion", "Is a long move used up?", ("daily bars", "short interest"), "All of it", "Reversal at five days was tested in Phase 5 and lost after costs; needs a new idea"),
    Planned("Supply and demand", "At which prices is there more to sell than to buy?", ("daily bars", "intraday bars"), "Daily bars", "Intraday history"),
    Planned("Institutional positioning", "Are large holders adding?", ("13F filings", "insider filings"), "Insider filings of living companies", "13F history; SEC bulk files ask for a contact address"),
    Planned("Options and order flow", "What do option buyers pay for?", ("option chains", "implied swings"), "Schwab chains since December 2026, three times a day", "At least six months of chains"),
    Planned("Macro and cross-asset", "Which stocks still have to follow rates, the dollar, oil, credit?", ("macro series", "funds"), "All of it", "Strategies 81, 84 to 86 test parts of it already; needs one that adds to them"),
    Planned("Market stress and liquidity", "When should the board be smaller?", ("VIX", "credit spreads", "breadth"), "All of it", "A rule for the whole board, tested as one"),
    Planned("Historical analogs", "What followed the days most like today?", ("the opportunity database",), "Nearest cases for each opportunity since Phase 4", "Its order of stocks did not hold in Phase 4; needs a better measure of likeness"),
)
