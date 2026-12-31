from dataclasses import dataclass

import pandas as pd

from .cost import CostModel
from .portfolio import PortfolioConstructor
from ..strategy.base import Strategy


@dataclass
class BacktestResult:
    equity_curve: pd.DataFrame      # columns: date, equity
    trade_log: pd.DataFrame         # columns: date, ticker, side, shares, price, commission
    net_return: float
    max_drawdown: float
    num_trades: int
    total_costs: float


def _max_drawdown(equities: list[float]) -> float:
    if not equities:
        return 0.0
    peak, mdd = equities[0], 0.0
    for e in equities:
        peak = max(peak, e)
        if peak > 0:
            mdd = max(mdd, (peak - e) / peak)
    return mdd


class BacktestEngine:
    def __init__(self, runner, initial_cash: float = 100000.0):
        self.runner = runner
        self.initial_cash = initial_cash

    def _price_panel(self, start: str, end: str):
        store = self.runner.store
        bars = store._read_table("bars")
        bars = bars[(bars["date"] >= start) & (bars["date"] <= end)]
        dates = sorted(bars["date"].unique())
        panel = {}
        for ticker in bars["ticker"].unique():
            h = store.history(ticker, start, end, as_of=end)   # adjusted (Phase-0 convention)
            panel[ticker] = {r["date"]: (float(r["open"]), float(r["close"]))
                             for _, r in h.iterrows()}
        return dates, panel

    def run(self, strategy: Strategy, constructor: PortfolioConstructor,
            cost_model: CostModel, start: str, end: str) -> BacktestResult:
        dates, panel = self._price_panel(start, end)
        cash = self.initial_cash
        positions: dict[str, int] = {}
        equity_curve, trade_log = [], []
        total_costs = 0.0
        last_day = {tk: max(p) for tk, p in panel.items() if p}
        pending: dict[str, float] | None = None
        last_close: dict[str, float] = {}   # carry-forward valuation across gaps

        def op(tk, d):
            return panel.get(tk, {}).get(d, (None, None))[0]

        def cp(tk, d):
            return panel.get(tk, {}).get(d, (None, None))[1]

        for i, d in enumerate(dates):
            # 1) execute pending orders at this day's OPEN
            if pending is not None:
                equity_open = cash + sum(
                    sh * (op(tk, d) if op(tk, d) is not None else last_close.get(tk, 0.0))
                    for tk, sh in positions.items())
                desired: dict[str, int] = {}
                for tk, w in pending.items():
                    px = op(tk, d)
                    if px is None or px <= 0:
                        continue
                    # size on the pre-cost price so gross & net take the identical
                    # share path; costs then only affect cash (clean attribution)
                    desired[tk] = int((equity_open * w) // px)
                # sells / reductions first (free up cash)
                for tk in list(positions.keys()):
                    px = op(tk, d)
                    if px is None:
                        continue
                    target = desired.get(tk, 0)
                    if target < positions[tk]:
                        sh = positions[tk] - target
                        fill = cost_model.sell_fill(px)
                        comm = cost_model.commission(sh * fill)
                        cash += sh * fill - comm
                        total_costs += comm + sh * (px - fill)
                        trade_log.append({"date": d, "ticker": tk, "side": "SELL",
                                          "shares": sh, "price": fill, "commission": comm})
                        positions[tk] = target
                        if positions[tk] == 0:
                            del positions[tk]
                # buys / increases
                for tk, target in desired.items():
                    cur = positions.get(tk, 0)
                    if target > cur:
                        sh = target - cur
                        px = op(tk, d)
                        fill = cost_model.buy_fill(px)
                        sh = min(sh, max(int(cash // fill), 0))        # never more than the cash there is
                        while sh > 0 and sh * fill + cost_model.commission(sh * fill) > cash + 1e-9:
                            sh -= 1
                        if sh <= 0:
                            continue
                        comm = cost_model.commission(sh * fill)
                        cash -= sh * fill + comm
                        total_costs += comm + sh * (fill - px)
                        trade_log.append({"date": d, "ticker": tk, "side": "BUY",
                                          "shares": sh, "price": fill, "commission": comm})
                        positions[tk] = cur + sh
                pending = None

            # 2) mark to market at this day's CLOSE (carry last close over gaps)
            invested = sum(
                sh * (cp(tk, d) if cp(tk, d) is not None else last_close.get(tk, 0.0))
                for tk, sh in positions.items())
            eq = cash + invested
            equity_curve.append({"date": d, "equity": eq, "invested": invested})
            for tk in positions:
                c = cp(tk, d)
                if c is not None:
                    last_close[tk] = c

            # a stock that never trades again is closed at its last price, not carried for ever
            for tk in [t for t in positions if last_day.get(t, d) <= d and i < len(dates) - 1]:
                sh, fill = positions.pop(tk), cost_model.sell_fill(last_close[tk])
                comm = cost_model.commission(sh * fill)
                cash += sh * fill - comm
                total_costs += comm + sh * (last_close[tk] - fill)
                trade_log.append({"date": d, "ticker": tk, "side": "SELL", "shares": sh, "price": fill, "commission": comm})

            # 3) generate signals as_of d -> pending for next open (skip the last day)
            if i < len(dates) - 1:
                signals = self.runner.run(strategy, as_of=d)
                pending = constructor.target_weights(signals)

        equities = [e["equity"] for e in equity_curve]
        net_return = equities[-1] / self.initial_cash - 1.0 if equities else 0.0
        return BacktestResult(
            equity_curve=pd.DataFrame(equity_curve, columns=["date", "equity", "invested"]),
            trade_log=pd.DataFrame(trade_log,
                                   columns=["date", "ticker", "side", "shares", "price", "commission"]),
            net_return=net_return,
            max_drawdown=_max_drawdown(equities),
            num_trades=len(trade_log),
            total_costs=total_costs,
        )

    def run_gross_and_net(self, strategy, constructor, cost_model, start, end):
        gross = self.run(strategy, constructor, CostModel.zero(), start, end)
        net = self.run(strategy, constructor, cost_model, start, end)
        return gross, net
