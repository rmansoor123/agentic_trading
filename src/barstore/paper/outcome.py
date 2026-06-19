import pandas as pd

_FAR = "9999-12-31"
OUTCOME_COLUMNS = ["as_of", "ticker", "direction", "forward_return",
                   "benchmark_return", "excess_return", "worked"]


class OutcomeEvaluator:
    """Realized forward return per logged recommendation, absolute and vs SPY (REQ-8.3)."""

    def __init__(self, store, horizon: int = 5):
        self.store = store
        self.horizon = horizon

    def _forward(self, bars: pd.DataFrame, as_of: str):
        fut = bars[bars["date"] > as_of].sort_values("date").reset_index(drop=True)
        if len(fut) < self.horizon:
            return None
        entry = float(fut.iloc[0]["open"])
        exit_ = float(fut.iloc[self.horizon - 1]["close"])
        return exit_ / entry - 1.0 if entry else None

    def evaluate(self, journal_df: pd.DataFrame) -> pd.DataFrame:
        results = []
        bench = self.store.benchmark("0000-01-01", _FAR, as_of=_FAR)
        for _, r in journal_df.iterrows():
            as_of = r["as_of"]
            bars = self.store.history(r["ticker"], "0000-01-01", _FAR, as_of=_FAR)
            fr = self._forward(bars, as_of)
            if fr is None:
                continue
            br = self._forward(bench, as_of)
            br = 0.0 if br is None else br
            excess = fr - br
            worked = excess > 0 if r["direction"] == "BUY" else excess < 0
            results.append({
                "as_of": as_of, "ticker": r["ticker"], "direction": r["direction"],
                "forward_return": fr, "benchmark_return": br,
                "excess_return": excess, "worked": worked,
            })
        return pd.DataFrame(results, columns=OUTCOME_COLUMNS)
