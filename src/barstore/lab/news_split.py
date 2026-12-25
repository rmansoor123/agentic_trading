"""Was a move driven by news? Article counts against the stock's own usual count.
Spec: docs/superpowers/specs/2026-12-25-news-study-design.md"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_ARTICLES, TIMES_USUAL, USUAL = 2, 2.0, 60


def counts_by_session(news: pd.DataFrame, days) -> pd.DataFrame:
    """Sessions x tickers article counts; an article on a closed day counts for the next session."""
    days = np.asarray(days)
    i = np.searchsorted(days, news["date"].astype(str).to_numpy())
    ok = (i < len(days)) & (news["date"].astype(str).to_numpy() >= days[0])
    x = news[ok].assign(session=days[i[ok]])
    return x.pivot_table(index="session", columns="ticker", values="count", aggfunc="sum") \
        .reindex(days).fillna(0.0)


def news_driven(counts: pd.DataFrame, window: int) -> pd.DataFrame:
    """True where the last `window` sessions had MIN_ARTICLES+ and TIMES_USUAL x the usual number,
    the usual being the mean of the USUAL sessions before that window."""
    now = counts.rolling(window, min_periods=window).sum()
    usual = counts.shift(window).rolling(USUAL, min_periods=USUAL).mean() * window
    return (now >= MIN_ARTICLES) & (now >= TIMES_USUAL * usual)
