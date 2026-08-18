"""Technical enrichment computed from a ticker's bar history (batch/precompute only)."""
from __future__ import annotations

import pandas as pd


def technicals(history: pd.DataFrame) -> dict:
    """52-week high/low + position (0=low, 1=high), and 20-day return volatility.
    `history` has at least date + close; assumed point-in-time (<= as_of)."""
    if history is None or history.empty:
        return {"week52_high": None, "week52_low": None, "week52_pos": None, "volatility_20d": 0.0}
    closes = history.sort_values("date")["close"].astype(float)
    last252 = closes.tail(252)
    hi, lo = float(last252.max()), float(last252.min())
    price = float(closes.iloc[-1])
    pos = (price - lo) / (hi - lo) if hi > lo else 0.5
    rets = closes.pct_change().dropna().tail(20)
    vol = float(rets.std(ddof=0)) if len(rets) else 0.0
    return {"week52_high": round(hi, 4), "week52_low": round(lo, 4),
            "week52_pos": round(pos, 4), "volatility_20d": round(vol, 4)}
