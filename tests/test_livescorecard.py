import types
import pandas as pd
from barstore.paper.livescorecard import LiveScorecard
from barstore.paper.outcome import OUTCOME_COLUMNS


def _outcomes(worked_flags, excess=0.01):
    rows = [{"as_of": "2020-01-02", "ticker": f"T{i}", "direction": "BUY",
             "forward_return": excess, "benchmark_return": 0.0,
             "excess_return": excess, "worked": w}
            for i, w in enumerate(worked_flags)]
    return pd.DataFrame(rows, columns=OUTCOME_COLUMNS)


def test_aggregates_win_rate_and_excess():
    sc = LiveScorecard.from_outcomes(_outcomes([True, True, False, True]))
    assert sc.num_evaluated == 4
    assert abs(sc.win_rate - 0.75) < 1e-9
    assert abs(sc.avg_excess_return - 0.01) < 1e-9


def test_divergence_flagged_when_far_below_backtest():
    backtest = types.SimpleNamespace(win_rate=0.60)
    sc = LiveScorecard.from_outcomes(_outcomes([True, False, False, False, False]),
                                     backtest_scorecard=backtest, divergence_threshold=0.25)
    assert sc.win_rate == 0.20
    assert sc.divergence is True
    assert "DIVERGENCE" in sc.note


def test_no_divergence_when_aligned():
    backtest = types.SimpleNamespace(win_rate=0.60)
    sc = LiveScorecard.from_outcomes(_outcomes([True, True, True, False, False]),
                                     backtest_scorecard=backtest, divergence_threshold=0.25)
    assert sc.divergence is False


def test_empty_outcomes_pending():
    sc = LiveScorecard.from_outcomes(_outcomes([]))
    assert sc.num_evaluated == 0
    assert sc.divergence is False
