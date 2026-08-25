"""Setup detection — named, tradeable patterns with their own entry/stop/target logic."""
from .base import SetupContext, SetupMatch, TradePlan, rr_ratio, risk_in_atr

__all__ = ["SetupContext", "SetupMatch", "TradePlan", "rr_ratio", "risk_in_atr"]
