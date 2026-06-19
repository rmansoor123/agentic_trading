from dataclasses import dataclass

import pandas as pd

from . import metrics, roundtrips
from . import benchmark as bench


def _drawdown_series(equity_curve: pd.DataFrame) -> pd.DataFrame:
    rows, peak = [], None
    for _, r in equity_curve.iterrows():
        e = float(r["equity"])
        peak = e if peak is None else max(peak, e)
        dd = (peak - e) / peak if peak > 0 else 0.0
        rows.append({"date": r["date"], "drawdown": dd})
    return pd.DataFrame(rows, columns=["date", "drawdown"])


@dataclass
class Scorecard:
    cagr: float
    sharpe: float
    sortino: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    avg_win: float
    avg_loss: float
    exposure: float
    turnover: float
    net_return: float
    num_trades: int
    benchmark_return: float
    verdict: str
    equity_series: pd.DataFrame
    drawdown_series: pd.DataFrame

    @classmethod
    def from_result(cls, result, benchmark_series, periods_per_year: int = 252,
                    rf: float = 0.0) -> "Scorecard":
        ec = result.equity_curve
        equity = [float(x) for x in ec["equity"]]
        invested = ([float(x) for x in ec["invested"]]
                    if "invested" in ec.columns else [0.0] * len(equity))
        rets = metrics.returns_from_equity(equity)
        trips = roundtrips.round_trips(result.trade_log)

        strat_cagr = metrics.cagr(equity, periods_per_year)
        strat_sharpe = metrics.sharpe(rets, rf, periods_per_year)

        b_closes = benchmark_series.sort_values("date")["close"].tolist()
        b_cagr = metrics.cagr(b_closes, periods_per_year)
        b_sharpe = metrics.sharpe(metrics.returns_from_equity(b_closes), rf, periods_per_year)

        total_notional = (float((result.trade_log["shares"] * result.trade_log["price"]).sum())
                          if len(result.trade_log) else 0.0)
        mean_equity = sum(equity) / len(equity) if equity else 0.0

        return cls(
            cagr=strat_cagr,
            sharpe=strat_sharpe,
            sortino=metrics.sortino(rets, rf, periods_per_year),
            max_drawdown=metrics.max_drawdown(equity),
            win_rate=roundtrips.win_rate(trips),
            profit_factor=roundtrips.profit_factor(trips),
            avg_win=roundtrips.avg_win(trips),
            avg_loss=roundtrips.avg_loss(trips),
            exposure=metrics.exposure(equity, invested),
            turnover=metrics.turnover(total_notional, mean_equity),
            net_return=result.net_return,
            num_trades=result.num_trades,
            benchmark_return=bench.buy_and_hold_return(benchmark_series),
            verdict=bench.verdict(strat_cagr, strat_sharpe, b_cagr, b_sharpe),
            equity_series=ec[["date", "equity"]].copy(),
            drawdown_series=_drawdown_series(ec),
        )
