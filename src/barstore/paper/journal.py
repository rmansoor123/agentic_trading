import os

import pandas as pd

JOURNAL_COLUMNS = ["as_of", "ticker", "direction", "score",
                   "suggested_weight", "entry_ref_price", "stop"]


class PaperJournal:
    """Parquet-backed log of daily recommendations (REQ-8.2)."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> pd.DataFrame:
        if not os.path.exists(self.path):
            return pd.DataFrame(columns=JOURNAL_COLUMNS)
        return pd.read_parquet(self.path)

    def record(self, report) -> None:
        rows = [{
            "as_of": report.as_of, "ticker": r.ticker, "direction": r.direction,
            "score": r.score, "suggested_weight": r.suggested_weight,
            "entry_ref_price": r.current_price, "stop": r.stop,
        } for r in report.recommendations if r.direction != "HOLD"]
        new = pd.DataFrame(rows, columns=JOURNAL_COLUMNS)
        existing = self.load()
        combined = pd.concat([existing, new], ignore_index=True) if not existing.empty else new
        combined.to_parquet(self.path, index=False)
