"""Volume as it was traded. The vendor sends prices as traded but volume already restated for every split up to the day it was fetched.
Our history was fetched in August 2026; since then each evening's bar is stored as it was. So price x volume was wrong before every split:
Nvidia 'traded' ten times its real dollars before June 2024, and a company that later joined ten shares into one traded a tenth. Found on 2027-01-02
(docs/PHASE_9_1_REPORT.md); tests/test_volume.py keeps it from coming back."""
from __future__ import annotations

import numpy as np

FETCHED = "2026-08-12"                                 # splits up to this day are inside the stored volume; the days of the fetch differ by a few sessions between stocks


def shares(dates: np.ndarray, splits, until: str) -> np.ndarray:
    """What one share of each day has become by `until`. dates ascending; splits: (ex date, new shares for one old)."""
    f = np.ones(len(dates))
    for ex, value in splits:
        if value > 0 and ex <= until:
            f[:np.searchsorted(dates, ex)] *= value
    return f


def as_traded(dates: np.ndarray, volume: np.ndarray, splits) -> np.ndarray:
    return np.asarray(volume, float) / shares(dates, splits, FETCHED)
