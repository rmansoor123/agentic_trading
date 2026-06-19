from dataclasses import dataclass, field

import pandas as pd


@dataclass
class ValidationReport:
    passed: bool = True                                # True when no fatal, store-wide issue
    quarantined: dict = field(default_factory=dict)    # ticker -> reason (non-fatal)


class QualityValidator:
    """Hard gate (DATA-1.11). Bad tickers are quarantined with a reason; clean
    tickers still pass. `passed` is True when no *fatal* (store-wide) issue exists.
    """

    def __init__(self, max_daily_return: float = 0.5):
        self.max_daily_return = max_daily_return

    def validate(self, bars: pd.DataFrame, actions: pd.DataFrame | None = None) -> ValidationReport:
        report = ValidationReport()
        if actions is None:
            actions = pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])

        for ticker, grp in bars.groupby("ticker"):
            grp = grp.sort_values("date").reset_index(drop=True)
            reason = self._check_ticker(ticker, grp, actions)
            if reason:
                report.quarantined[ticker] = reason
        return report

    def _check_ticker(self, ticker: str, grp: pd.DataFrame, actions: pd.DataFrame) -> str | None:
        if (grp[["open", "high", "low", "close"]] <= 0).any().any():
            return "non-positive price"
        if (grp["volume"] < 0).any():
            return "negative volume"
        if (grp["high"] < grp["low"]).any():
            return "OHLC inconsistency: high < low"
        if ((grp["high"] < grp["open"]) | (grp["high"] < grp["close"]) |
                (grp["low"] > grp["open"]) | (grp["low"] > grp["close"])).any():
            return "OHLC inconsistency: high/low does not bracket open/close"

        action_dates = set(actions[actions["ticker"] == ticker]["ex_date"])
        rets = grp["close"].pct_change().abs()
        for i in range(1, len(grp)):
            if rets.iloc[i] > self.max_daily_return and grp.iloc[i]["date"] not in action_dates:
                return f"bad tick: {rets.iloc[i]:.1%} move on {grp.iloc[i]['date']} with no corp action"
        return None
