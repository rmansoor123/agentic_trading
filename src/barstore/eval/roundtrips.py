from collections import deque


def round_trips(trade_log) -> list[float]:
    """FIFO-match SELLs against prior BUYs per ticker; return realized P&L per matched
    lot, with per-share commissions from both legs subtracted."""
    lots: dict[str, deque] = {}
    pnls = []
    rows = trade_log.sort_values("date").to_dict("records") if len(trade_log) else []
    for r in rows:
        tk, side = r["ticker"], r["side"]
        sh, px, comm = int(r["shares"]), float(r["price"]), float(r["commission"])
        lots.setdefault(tk, deque())
        if side == "BUY":
            cps = comm / sh if sh else 0.0
            lots[tk].append([sh, px, cps])
        elif side == "SELL":
            sell_cps = comm / sh if sh else 0.0
            remaining = sh
            while remaining > 0 and lots[tk]:
                lot = lots[tk][0]
                matched = min(remaining, lot[0])
                pnl = matched * (px - lot[1]) - matched * lot[2] - matched * sell_cps
                pnls.append(pnl)
                lot[0] -= matched
                remaining -= matched
                if lot[0] == 0:
                    lots[tk].popleft()
    return pnls


def win_rate(pnls: list[float]) -> float:
    if not pnls:
        return 0.0
    return sum(1 for p in pnls if p > 0) / len(pnls)


def profit_factor(pnls: list[float]) -> float:
    wins = sum(p for p in pnls if p > 0)
    losses = sum(-p for p in pnls if p < 0)
    if losses == 0:
        return float("inf") if wins > 0 else 0.0
    return wins / losses


def avg_win(pnls: list[float]) -> float:
    w = [p for p in pnls if p > 0]
    return sum(w) / len(w) if w else 0.0


def avg_loss(pnls: list[float]) -> float:
    losing = [p for p in pnls if p < 0]
    return sum(losing) / len(losing) if losing else 0.0
