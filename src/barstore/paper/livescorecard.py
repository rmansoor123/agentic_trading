from dataclasses import dataclass


@dataclass
class LiveScorecard:
    num_evaluated: int
    win_rate: float
    avg_excess_return: float
    avg_forward_return: float
    expected_win_rate: float
    divergence: bool
    note: str

    @classmethod
    def from_outcomes(cls, outcomes, backtest_scorecard=None,
                      divergence_threshold: float = 0.25) -> "LiveScorecard":
        expected = float(backtest_scorecard.win_rate) if backtest_scorecard is not None else 0.0
        n = len(outcomes)
        if n == 0:
            return cls(0, 0.0, 0.0, 0.0, expected, False, "no evaluated outcomes yet")
        win_rate = float(outcomes["worked"].mean())
        avg_excess = float(outcomes["excess_return"].mean())
        avg_fwd = float(outcomes["forward_return"].mean())
        divergence = backtest_scorecard is not None and (expected - win_rate) > divergence_threshold
        note = (f"DIVERGENCE: realized win-rate {win_rate:.0%} far below backtest "
                f"{expected:.0%} — likely overfit or wrong cost model"
                if divergence else "in line with backtest expectation")
        return cls(n, win_rate, avg_excess, avg_fwd, expected, divergence, note)
