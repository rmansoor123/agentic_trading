"""The signal catalog: Phase-1 price/volume, lottery and liquidity signals (`default_registry`),
plus Phase-2 earnings, insider and sentiment signals (`full_registry`), each with a declared
orientation and the reason.

Exact duplicates are left out (dist_52w_high is drawdown_from_high under another name).
Near-duplicates stay in: the redundancy step keeps the stronger of any two passing
signals correlated above 0.8, which is a measured decision rather than a guess.
"""
from __future__ import annotations

from barstore.lab.registry import Registry, Signal

# (name, column, orientation, family, rationale)
_ONE_WAY = [
    ("reversal_1d", "ret_1d", -1, "price_volume", "short-term reversal (Jegadeesh 1990)"),
    ("reversal_5d", "ret_5d", -1, "price_volume", "one-week reversal"),
    ("reversal_10d", "ret_10d", -1, "price_volume", "two-week reversal"),
    ("ma_cross_trend", "ma_cross", 1, "price_volume", "50/200-day trend"),
    ("near_52w_high", "pct_52w", 1, "price_volume", "52-week-high anchoring (George & Hwang 2004)"),
    ("shallow_drawdown", "drawdown_from_high", 1, "price_volume", "names near their highs keep leading"),
    ("off_the_lows", "dist_52w_low", 1, "price_volume", "distance above the 52-week low"),
    ("trend_slope", "trend_slope", 1, "price_volume", "63-day log-price slope"),
    ("trend_quality", "trend_r2", 1, "price_volume", "smooth trends persist"),
    ("ma_slope", "ma_slope", 1, "price_volume", "rising long average"),
    ("di_spread", "di_spread", 1, "price_volume", "directional movement"),
    ("low_atr", "atr_pct", -1, "price_volume", "low-volatility anomaly (Baker, Bradley & Wurgler 2011)"),
    ("low_realized_vol", "realized_vol", -1, "price_volume", "low-volatility anomaly"),
    ("low_downside_vol", "downside_vol", -1, "price_volume", "low downside risk"),
    ("calm_vs_own_history", "vol_percentile", -1, "price_volume", "volatility low for this name"),
    ("narrow_bands", "bollinger_width", -1, "price_volume", "compressed volatility"),
    ("low_beta", "beta", -1, "price_volume", "betting against beta (Frazzini & Pedersen 2014)"),
    ("money_flow", "chaikin_money_flow", 1, "price_volume", "accumulation"),
    ("up_volume", "up_down_volume_ratio", 1, "price_volume", "volume on up days"),
    ("max_daily_return", "max_ret_21", -1, "lottery", "MAX effect (Bali, Cakici & Whitelaw 2011)"),
    ("idiosyncratic_vol", "ivol_63", -1, "lottery", "idiosyncratic-volatility puzzle (Ang et al. 2006)"),
    ("return_skew", "skew_63", -1, "lottery", "lottery preference (Boyer, Mitton & Vorkink 2010)"),
    ("illiquidity", "log_dollar_volume", -1, "liquidity", "illiquidity premium (Amihud 2002); ICIR -0.49 measured 2026-09-08"),
]

# The leaders family (2026-12-19, spec docs/superpowers/specs/2026-12-19-market-view-design.md
# section C; columns from barstore.lab.leader_signals). All declared +1: leaders keep leading.
_LEADERS = [
    ("momentum_12_1", "mom_12_1", "12-1 month momentum (Jegadeesh & Titman 1993)"),
    ("momentum_6_1", "mom_6_1", "6-1 month momentum"),
    ("rs_vs_spy_63", "rs_spy_63", "relative strength vs SPY, 63 sessions"),
    ("rs_vs_spy_126", "rs_spy_126", "relative strength vs SPY, 126 sessions"),
    ("rs_vs_industry_63", "rs_ind_63", "strength vs own industry (Moskowitz & Grinblatt 1999 "
     "separate industry from stock momentum)"),
    ("rs_line_high", "rs_line_high", "relative-strength line at a new high (O'Neil)"),
    ("leader_in_drawdown", "leader_dd", "near its high while SPY is 5%+ off its high"),
    ("down_day_resilience_20", "resil_20", "holds up on market down days (20 sessions)"),
    ("down_day_resilience_60", "resil_60", "holds up on market down days (60 sessions)"),
    ("new_listing_momentum", "new_listing_ret", "return since listing, 21-125 sessions old"),
]
LEADER_SIGNAL_NAMES: tuple[str, ...] = tuple(n for n, *_ in _LEADERS)

# column -> (name if +1, name if -1, rationale)
_BOTH_WAYS = {
    "rsi": ("rsi_strength", "rsi_reversal", "RSI: momentum or mean reversion"),
    "clv": ("strong_close", "weak_close", "close location in the day's range"),
    "pullback_20d": ("near_20d_high", "deep_pullback", "pullback from the 20-day high"),
    "range_contraction": ("range_expanding", "range_contracting", "5-day vs 20-day range"),
    "volume_dryup": ("volume_rising", "volume_drying_up", "5-day vs 20-day volume"),
    "money_flow_index": ("mfi_strength", "mfi_reversal", "money flow index"),
    "ret_3d": ("follow_through_3d", "reversal_3d", "3-day return"),
    "squeeze_percentile": ("bands_wide_vs_history", "bands_tight_vs_history", "band width vs own year"),
}
AMBIGUOUS_COLUMNS: tuple[str, ...] = tuple(_BOTH_WAYS)


def default_registry() -> Registry:
    reg = Registry()
    for name, column, orientation, family, why in _ONE_WAY:
        reg.register(Signal(name=name, family=family, orientation=orientation,
                            column=column, rationale=why))
    for column, (up, down, why) in _BOTH_WAYS.items():
        reg.register(Signal(name=up, family="price_volume", orientation=1, column=column,
                            rationale=why + " (higher is better)"))
        reg.register(Signal(name=down, family="price_volume", orientation=-1, column=column,
                            rationale=why + " (lower is better)"))
    for name, column, why in _LEADERS:
        reg.register(Signal(name=name, family="leaders", orientation=1, column=column,
                            rationale=why))
    return reg


# Phase 2 — event signals (columns from barstore.lab.event_signals)
_EVENT_ONE_WAY = [
    ("earnings_surprise", "eps_surprise", 1, "earnings",
     "post-earnings drift (Bernard & Thomas 1989)"),
    ("earnings_surprise_vs_price", "eps_surprise_price", 1, "earnings",
     "surprise scaled by price (SUE variant)"),
    ("earnings_reaction", "earnings_reaction", 1, "earnings",
     "announcement-return drift (Chan, Jegadeesh & Lakonishok 1996)"),
    ("sue_yoy", "sue_yoy", 1, "earnings",
     "standardized unexpected earnings vs a year ago (Foster, Olsen & Shevlin 1984)"),
    ("beat_streak", "beat_streak", 1, "earnings",
     "consecutive estimate beats (Loh & Warachka 2012)"),
    ("insider_buying_30d", "insider_buyers_30", 1, "insider",
     "insider purchases predict returns (Lakonishok & Lee 2001)"),
    ("insider_buying_90d", "insider_buyers_90", 1, "insider", "clustered insider buying"),
    ("insider_net_buying", "insider_net_buy_90", 1, "insider",
     "net open-market buying vs trading volume, among names with insider activity"),
]
# column -> (name if +1, name if -1, family, rationale)
_EVENT_BOTH_WAYS = {
    "days_since_report": ("late_in_quarter", "fresh_report", "earnings",
                          "earnings-announcement premium (Frazzini & Lamont 2007) vs "
                          "fresh-news drift"),
    "news_tone_7d": ("tone_continuation", "tone_reversal", "sentiment",
                     "news tone: underreaction (Tetlock 2007) or overreaction"),
    "news_attention": ("attention_continuation", "attention_reversal", "sentiment",
                       "attention spike: momentum or attention-driven overpricing "
                       "(Barber & Odean 2008)"),
}
EVENT_SIGNAL_NAMES: tuple[str, ...] = (
    tuple(n for n, *_ in _EVENT_ONE_WAY)
    + tuple(x for up, down, *_ in _EVENT_BOTH_WAYS.values() for x in (up, down)))


# event table -> signal family it feeds
TABLE_FAMILY = {"earnings": "earnings", "insider": "insider", "sentiment": "sentiment"}


def full_registry(families: set[str] | None = None) -> Registry:
    """Phase-1 signals plus the Phase-2 event signals — only those whose family is in
    `families` when given (Phase-1 signals always)."""
    reg = default_registry()
    for name, column, orientation, family, why in _EVENT_ONE_WAY:
        if families is not None and family not in families:
            continue
        reg.register(Signal(name=name, family=family, orientation=orientation,
                            column=column, rationale=why))
    for column, (up, down, family, why) in _EVENT_BOTH_WAYS.items():
        if families is not None and family not in families:
            continue
        reg.register(Signal(name=up, family=family, orientation=1, column=column,
                            rationale=why + " (higher is better)"))
        reg.register(Signal(name=down, family=family, orientation=-1, column=column,
                            rationale=why + " (lower is better)"))
    return reg
