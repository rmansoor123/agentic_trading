def build_summary(new_buys: int, exits: int, breached: bool, drawdown: float = 0.0) -> str:
    if breached:
        return f"⚠️ RISK LIMIT BREACHED (drawdown {drawdown:.0%}) — no new buys."
    buys_word = "buy" if new_buys == 1 else "buys"
    exits_word = "exit" if exits == 1 else "exits"
    return f"{new_buys} new {buys_word}, {exits} {exits_word}; portfolio risk within limits."
