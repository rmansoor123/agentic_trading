from ..risk.stops import stop_level
from ..risk.drawdown import DrawdownBreaker
from ..strategy.signal import Signal, Direction
from ..strategy.runner import signal_window_start
from .recommendation import Recommendation, DailyReport
from .summary import build_summary

_EARLY = "1900-01-01"


class ReportBuilder:
    def __init__(self, store, ranker, risk_constructor, account_value: float,
                 stop_pct: float = 0.08, max_drawdown: float = 0.2, recent_window: int = 5,
                 target_r: float = 2.0, risk_per_trade: float = 0.01):
        self.store = store
        self.ranker = ranker
        self.risk = risk_constructor
        self.account_value = account_value
        self.stop_pct = stop_pct
        self.breaker = DrawdownBreaker(max_drawdown)
        self.recent_window = recent_window
        self.target_r = target_r
        self.risk_per_trade = risk_per_trade

    def _history(self, ticker, as_of):
        # bounded window: _price/_recent_return only need the most recent bars
        return self.store.history(ticker, signal_window_start(as_of), as_of, as_of).sort_values("date")

    def _price(self, ticker, as_of) -> float:
        h = self._history(ticker, as_of)
        return float(h.iloc[-1]["close"]) if len(h) else 0.0

    def _recent_return(self, ticker, as_of) -> float:
        closes = self._history(ticker, as_of)["close"].tolist()
        if len(closes) <= self.recent_window:
            return 0.0
        old = closes[-1 - self.recent_window]
        return closes[-1] / old - 1.0 if old else 0.0

    def build(self, as_of: str, current_holdings=None, equity_curve=None) -> DailyReport:
        current_holdings = set(current_holdings or [])
        equity_curve = list(equity_curve or [])
        ranked = self.ranker.rank(as_of)
        breached = self.breaker.should_halt(equity_curve) if equity_curve else False

        buys = [r for r in ranked if r.direction == Direction.BUY]
        weights = {}
        if not breached and buys:
            signals = [Signal(r.ticker, Direction.BUY, max(0, int(round(r.composite_score))),
                              {}, "ranked", as_of)
                       for r in buys]
            weights = self.risk.target_weights(signals)

        recs = []
        for r in ranked:
            w = weights.get(r.ticker, 0.0)
            price = self._price(r.ticker, as_of)
            stop = stop_level(price, self.stop_pct) if (r.direction == Direction.BUY and w > 0) else None

            # actionable BUY -> risk-based sizing + R-multiple target
            target = risk_per_share = None
            suggested_shares = 0
            suggested_dollars = w * self.account_value
            if stop is not None and price > stop:
                risk_per_share = price - stop
                target = price + self.target_r * risk_per_share
                suggested_shares = int((self.account_value * self.risk_per_trade) // risk_per_share)
                suggested_dollars = suggested_shares * price

            recs.append(Recommendation(
                ticker=r.ticker, direction=r.direction, rank=r.rank, score=r.composite_score,
                contributions=r.contributions, current_price=price,
                suggested_weight=w, suggested_dollars=suggested_dollars,
                stop=stop, recent_return=self._recent_return(r.ticker, as_of),
                rules=r.rules, target=target, risk_per_share=risk_per_share,
                suggested_shares=suggested_shares))

        new_buys = sum(1 for rec in recs
                       if rec.direction == Direction.BUY and rec.suggested_weight > 0
                       and rec.ticker not in current_holdings)
        held_buys = {rec.ticker for rec in recs if rec.direction == Direction.BUY}
        exits = sum(1 for t in current_holdings if t not in held_buys)
        dd = self.breaker.current_drawdown(equity_curve) if equity_curve else 0.0

        return DailyReport(
            as_of=as_of,
            summary=build_summary(new_buys, exits, breached, dd),
            risk_status="breached" if breached else "within limits",
            survivorship_biased=self.store.is_survivorship_biased(),
            recommendations=recs,
        )
