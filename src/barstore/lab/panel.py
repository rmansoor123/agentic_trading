"""The lab panel: one row per (ticker, date) inside the tradeable universe, carrying
every signal column and the forward return at every bucket horizon.

Built from split- and dividend-ADJUSTED bars for every return (signals and forward
returns). The universe gate and dollar volume use RAW close x RAW volume: prices
back-adjusted to the run's end date already know about later splits (a stock that will
reverse-split 1:10 shows ten times its traded price before the split), so gating on them
would let future losers into the history. The panel is computed in ticker chunks
(rolling metrics are per ticker) and reduced to universe rows and the needed columns as
float32 straight away, so 10 years of the full market fits in memory.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.adjust.engine import adjust_bars
from barstore.calibration import add_professional, attach_forward_returns, build_panel
from barstore.lab.event_signals import EventTables, add_event_signals
from barstore.lab import volume as V
from barstore.lab.leader_signals import (LEADER_COLUMNS, LeaderContext, add_leader_signals,
                                         young_rows)
from barstore.lab.price_signals import add_lab_signals, raw_dollar_volume_20
from barstore.lab.registry import ALL_HORIZONS
from barstore.lab.universes import market_cap_series

_BAR_COLS = ["ticker", "date", "open", "high", "low", "close", "volume"]


def load_adjusted_bars(store, tickers, start: str, end: str,
                       sessions: set[str] | None = None) -> pd.DataFrame:
    """Adjusted OHLC (as of `end`), raw volume, `raw_close` — the close as traded that
    day, for the point-in-time universe gate and dollar volume — and `split_close`, that
    close on today's split basis without dividends (x today's shares = market cap)."""
    actions = store._read_table("corporate_actions")
    splits = {t: g for t, g in actions[actions["type"] == "split"].groupby("ticker")}
    no_splits = actions.iloc[0:0]
    frames = []
    for t in tickers:
        h = store.history(t, start, end, as_of=end)
        if h.empty:
            continue
        raw = store.history(t, start, end, as_of=end, adjusted=False)
        if not np.array_equal(raw["date"].to_numpy(), h["date"].to_numpy()):
            raise ValueError(f"{t}: raw and adjusted bars are not aligned")
        split = adjust_bars(raw, splits.get(t, no_splits), end)
        if t in splits:
            h = h.assign(volume=V.as_traded(h["date"].astype(str).to_numpy(object), h["volume"].to_numpy(float), zip(splits[t]["ex_date"].astype(str), splits[t]["value"].astype(float))))
        frames.append(h[_BAR_COLS].assign(raw_close=raw["close"].to_numpy(),
                                          split_close=split["close"].to_numpy()))
    if not frames:
        return pd.DataFrame(columns=[*_BAR_COLS, "raw_close", "split_close"])
    bars = pd.concat(frames, ignore_index=True)
    if sessions is not None:
        bars = bars[bars["date"].isin(sessions)]
    return bars.reset_index(drop=True)


def load_benchmark(store, start: str, end: str,
                   sessions: set[str] | None = None) -> pd.DataFrame:
    """Adjusted SPY as of `end`, restricted to trading sessions when given — the same
    session filter as the stock bars, so regime and SPY returns use the same calendar."""
    bench = store.benchmark(start, end, as_of=end)
    if sessions is not None and not bench.empty:
        bench = bench[bench["date"].isin(sessions)].reset_index(drop=True)
    return bench


def gate_inputs(p: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """(price, 20-day mean dollar volume) the universe gate reads — both RAW, as traded."""
    return p["raw_close"], raw_dollar_volume_20(p)


def market_regime(bench: pd.DataFrame, window: int = 63) -> pd.Series:
    """'up' where SPY's trailing `window`-session return is positive, else 'down'."""
    b = bench.drop_duplicates("date").sort_values("date").set_index("date")["close"]
    trail = (b / b.shift(window) - 1).dropna()
    return trail.map(lambda x: "up" if x > 0 else "down")


def benchmark_forward_returns(bench: pd.DataFrame, horizons) -> pd.DataFrame:
    """SPY's forward return per date (index) and horizon (column), on the same terms as a
    stock's: enter at the next open, exit at the close `h` sessions later."""
    b = bench.drop_duplicates("date").sort_values("date").set_index("date")
    entry = b["open"].shift(-1)
    return pd.DataFrame({h: b["close"].shift(-h) / entry - 1.0 for h in horizons})


def prepare_returns(panel: pd.DataFrame, horizons, lo: float = 0.01,
                    hi: float = 0.99, bound_rows: pd.Series | None = None) -> pd.DataFrame:
    """Winsorise each date's forward returns at its [lo, hi] quantiles. `bound_rows`
    (a boolean mask) limits which rows set the bounds — every row is still clipped."""
    if panel.empty:
        for h in horizons:
            panel[f"w_fwd_{h}"] = pd.Series(dtype="float32")
            panel[f"mkt_{h}"] = pd.Series(dtype="float32")
        return panel
    for h in horizons:
        col = f"fwd_{h}d"
        src = panel if bound_rows is None else panel[bound_rows]
        q = src.groupby("date")[col].quantile([lo, hi]).unstack()
        low = panel["date"].map(q[lo])
        high = panel["date"].map(q[hi])
        w = panel[col].clip(lower=low, upper=high).astype("float32")
        panel[f"w_fwd_{h}"] = w
        panel[f"mkt_{h}"] = w.groupby(panel["date"]).transform("mean").astype("float32")
    return panel


def build_lab_panel(bars: pd.DataFrame, bench: pd.DataFrame, columns: list[str],
                    horizons=ALL_HORIZONS, min_price: float = 5.0,
                    min_dollar_volume: float = 1e6, chunk: int = 500,
                    keep_from: str | None = None,
                    events: EventTables | None = None,
                    min_market_cap: float = 0.0, shares=None,
                    leaders: LeaderContext | None = None) -> pd.DataFrame:
    """`keep_from`: drop rows dated before it (the warm-up) chunk by chunk, so the full
    pre-trim panel is never held. Signals and forward returns are computed per ticker
    first and winsorising is per date, so this equals trimming the finished panel.
    `min_market_cap` > 0 also gates on the point-in-time market cap (split_close x
    `shares`, a ticker -> share count mapping); rows with no share count are dropped.
    `leaders`: context for the leaders family (industry index, first-trade dates). When
    `new_listing_ret` is requested, listings too young for the panel builder are added
    with that column only, and they do not move any date's winsorising bounds."""
    if min_market_cap > 0 and shares is None:
        raise ValueError("a market-cap gate needs share counts")
    fwd_cols = [f"fwd_{h}d" for h in horizons]
    keep = ["ticker", "date", *columns, *fwd_cols]
    tickers = bars["ticker"].unique()
    want_leaders = any(c in LEADER_COLUMNS for c in columns)
    want_young = "new_listing_ret" in columns
    parts = []
    for i in range(0, len(tickers), chunk):
        b = bars[bars["ticker"].isin(tickers[i:i + chunk])]
        if want_young:
            y = young_rows(b, bench, leaders or LeaderContext(), horizons)
            if not y.empty:
                price, dv20 = gate_inputs(y)
                ok = (price >= min_price) & (dv20 >= min_dollar_volume)
                if min_market_cap > 0:
                    ok &= market_cap_series(y, shares) >= min_market_cap
                if keep_from is not None:
                    ok &= y["date"] >= keep_from
                y = y.loc[ok, [c for c in keep if c in y.columns]].reindex(columns=keep)
                num = [c for c in keep if c not in ("ticker", "date")]
                y[num] = y[num].astype("float32")
                parts.append(y.assign(_young=True))
        p = build_panel(b)
        if p.empty:
            continue
        p = add_professional(p, bench)
        p = add_lab_signals(p, bench)
        if want_leaders:
            p = add_leader_signals(p, bench, leaders)
        if events is not None:
            p = add_event_signals(p, events, bench)
        p = attach_forward_returns(p, horizons, sessions=sorted(set(bench["date"])) if len(bench) else None)
        missing = [c for c in columns if c not in p.columns]
        if missing:
            raise KeyError(f"panel has no column(s) {missing}")
        price, dv20 = gate_inputs(p)
        universe = (price >= min_price) & (dv20 >= min_dollar_volume)
        if min_market_cap > 0:
            universe &= market_cap_series(p, shares) >= min_market_cap
        if keep_from is not None:
            universe &= p["date"] >= keep_from
        p = p.loc[universe, keep]
        num = [c for c in keep if c not in ("ticker", "date")]
        p[num] = p[num].astype("float32")
        parts.append(p)
    if not parts:
        return prepare_returns(pd.DataFrame(columns=["regime", *keep]), horizons)
    panel = pd.concat(parts, ignore_index=True)
    young = panel.pop("_young").eq(True) if "_young" in panel.columns else None
    panel["regime"] = panel["date"].map(market_regime(bench))
    return prepare_returns(panel, horizons, bound_rows=None if young is None else ~young)
