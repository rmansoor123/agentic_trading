import pandas as pd

PRICE_COLS = ["open", "high", "low", "close"]


def _ratio_for_action(action: dict, bars: pd.DataFrame) -> float:
    """Back-adjustment ratio applied to all bars strictly BEFORE the ex_date."""
    if action["type"] == "split":
        # value = new shares per old share (2.0 for a 2:1) -> older prices * 1/value
        return 1.0 / float(action["value"])
    if action["type"] == "dividend":
        ex_date = action["ex_date"]
        prior = bars[bars["date"] < ex_date]
        if prior.empty:
            return 1.0
        prev_close = float(prior.iloc[-1]["close"])
        if prev_close <= 0:
            return 1.0
        return (prev_close - float(action["value"])) / prev_close
    return 1.0


def adjust_bars(bars: pd.DataFrame, actions: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """Return point-in-time adjusted bars for dates <= as_of.

    Only corporate actions with ex_date <= as_of are applied (DATA-1.6). Volume
    is left raw — liquidity filters use raw dollar volume (DATA-1.7).
    """
    bars = bars[bars["date"] <= as_of].sort_values("date").reset_index(drop=True).copy()
    if bars.empty:
        return bars

    known = actions[actions["ex_date"] <= as_of].sort_values("ex_date") \
        if not actions.empty else actions

    factor = pd.Series(1.0, index=bars.index)
    for _, action in known.iterrows():
        ratio = _ratio_for_action(action.to_dict(), bars)
        factor[bars["date"] < action["ex_date"]] *= ratio

    for col in PRICE_COLS:
        bars[col] = bars[col] * factor
    return bars
