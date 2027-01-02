"""What is moving the market right now — pure, no IO.

Inputs are the S&P 500 weights (SPY holdings snapshot), the latest delayed quote per
ticker (EODHD `real-time`, 15-20 min behind, one API call per ticker), optional fresher
prices from the live trade stream, and each name's 20-day average daily volume.

A stock's contribution to the index today is `weight * return`, return measured from
the previous close. Quotes whose timestamp is not today (ET) are stale — before the
delayed feed catches up after the open, or on a market holiday — and are excluded
rather than counted as yesterday's move.

Volume comes only from the quotes: the stream is one exchange (Cboe EDGX), a small
slice of the consolidated tape, so its volume is not comparable to the daily average.
"""
from __future__ import annotations

import math

import pandas as pd

from .rvol import ET, expected_fraction, session_minute

QUOTE_COLUMNS = ["ticker", "ts", "open", "high", "low", "close", "prev_close", "volume",
                 "polled_at"]


def batches(tickers: list[str], size: int = 20) -> list[list[str]]:
    return [tickers[i:i + size] for i in range(0, len(tickers), size)]


def vendor_symbol(ticker: str) -> str:
    """EODHD spells share classes with a hyphen (BRK-B.US)."""
    return f"{ticker.replace('.', '-')}.US"


def _num(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v if math.isfinite(v) else math.nan


def parse_quotes(rows: list[dict], polled_at: float) -> pd.DataFrame:
    """Vendor rows -> QUOTE_COLUMNS. Rows with no usable price are dropped ('NA' is
    what the vendor returns for an unknown or halted symbol)."""
    out = []
    for r in rows or []:
        code = str(r.get("code", ""))
        if not code:
            continue
        t = code[:-3] if code.endswith(".US") else code
        close = _num(r.get("close"))
        if math.isnan(close) or close <= 0:
            continue
        out.append({"ticker": t, "ts": _num(r.get("timestamp")), "open": _num(r.get("open")),
                    "high": _num(r.get("high")), "low": _num(r.get("low")), "close": close,
                    "prev_close": _num(r.get("previousClose")), "volume": _num(r.get("volume")),
                    "polled_at": float(polled_at)})
    return pd.DataFrame(out, columns=QUOTE_COLUMNS)


def latest(quotes: pd.DataFrame) -> pd.DataFrame:
    if quotes is None or quotes.empty:
        return pd.DataFrame(columns=QUOTE_COLUMNS)
    q = quotes.sort_values(["ticker", "polled_at", "ts"], kind="stable")
    return q.drop_duplicates("ticker", keep="last").reset_index(drop=True)


def _row(r, extra=()) -> dict:
    d = {"ticker": r["ticker"], "name": r.get("name"), "sector": r.get("sector"),
         "weight": float(r["weight"]), "price": float(r["last"]),
         "ret": float(r["ret"]), "contrib": float(r["contrib"])}
    for k in extra:
        v = r.get(k)
        d[k] = None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)
    return d


def compute_movers(holdings: pd.DataFrame, quotes: pd.DataFrame, today: str,
                   adv: dict[str, float] | None = None, curve: list[float] | None = None,
                   stream: dict[str, dict] | None = None, top: int = 10) -> dict:
    """holdings: ticker, name, sector, weight (fraction of SPY). quotes: QUOTE_COLUMNS,
    any number of polls (the latest per ticker is used). stream: ticker -> {price, ts}."""
    adv = adv or {}
    stream = stream or {}
    q = latest(quotes)
    if not q.empty:
        qday = pd.to_datetime(q["ts"], unit="s", utc=True).dt.tz_convert(ET).dt.date.astype(str)
        q = q.assign(fresh=(qday == today).values)
    else:
        q = q.assign(fresh=pd.Series(dtype=bool))
    h = holdings[["ticker", "name", "sector", "weight"]].copy()
    df = h.merge(q, on="ticker", how="left")
    df["fresh"] = df["fresh"].fillna(False).astype(bool)

    # fresher stream price wins for the price; volume stays from the consolidated quote
    def _last(r):
        s = stream.get(r["ticker"])
        if s and r["fresh"] and s.get("price") and (s.get("ts") or 0) > (r["ts"] or 0):
            return float(s["price"]), "stream"
        return r["close"], "quote"
    if len(df):
        lp = df.apply(_last, axis=1, result_type="expand")
        df["last"], df["price_source"] = lp[0], lp[1]
    else:
        df["last"], df["price_source"] = [], []
    for k in ("last", "prev_close", "volume", "ts"):                       # without a single quote of the day these columns have no type, and dividing them fails
        df[k] = pd.to_numeric(df[k], errors="coerce").astype(float)
    live = df[df["fresh"] & df["prev_close"].gt(0) & df["last"].notna()].copy()
    live["ret"] = live["last"] / live["prev_close"] - 1.0
    live["contrib"] = live["weight"] * live["ret"]

    minute = session_minute(pd.to_datetime(live["ts"], unit="s", utc=True)) if len(live) else []
    live["minute"] = list(minute)
    live["adv20"] = live["ticker"].map(adv).astype(float)
    frac = live["minute"].map(lambda m: expected_fraction(m, curve)) if len(live) else []
    live["expected_volume"] = live["adv20"] * pd.Series(list(frac), index=live.index, dtype=float)
    live["rvol"] = (live["volume"] / live["expected_volume"]).where(live["expected_volume"] > 0)

    srt = live.sort_values("contrib", ascending=False)
    up = [_row(r, ("rvol",)) for _, r in srt.head(top).iterrows() if r["contrib"] > 0]
    down = [_row(r, ("rvol",)) for _, r in srt.iloc[::-1].head(top).iterrows() if r["contrib"] < 0]
    rv = live[live["rvol"].notna()].sort_values("rvol", ascending=False).head(top)
    unusual = [_row(r, ("rvol", "volume", "adv20")) for _, r in rv.iterrows()]

    sec = (live.groupby("sector", dropna=False)
               .agg(weight=("weight", "sum"), contrib=("contrib", "sum"), n=("ticker", "count"))
               .reset_index())
    sec["ret"] = sec["contrib"] / sec["weight"].where(sec["weight"] > 0)
    sectors = [{"sector": (s if isinstance(s, str) else "Other"), "weight": float(w),
                "contrib": float(c), "ret": (None if pd.isna(r) else float(r)), "n": int(n)}
               for s, w, c, r, n in sec.sort_values("contrib", ascending=False)[
                   ["sector", "weight", "contrib", "ret", "n"]].itertuples(index=False)]

    covered_w = float(live["weight"].sum())
    return {
        "as_of": (float(live["ts"].max()) if len(live) else None),
        "polled_at": (float(q["polled_at"].max()) if len(q) else None),
        "index_move": float(live["contrib"].sum()),               # sum of weight*ret
        "index_move_scaled": (float(live["contrib"].sum() / covered_w) if covered_w else None),
        "covered_weight": covered_w,
        "n_fresh": int(len(live)), "n_holdings": int(len(h)),
        "n_stale": int((df["ticker"].isin(q["ticker"]) & ~df["fresh"]).sum()),
        "advancers": int((live["ret"] > 0).sum()), "decliners": int((live["ret"] < 0).sum()),
        "top_up": up, "top_down": down, "unusual_volume": unusual, "sectors": sectors,
        "curve_source": "measured" if curve else "linear",
    }


def quote_view(quotes: pd.DataFrame, today: str, adv: dict[str, float] | None = None,
               curve: list[float] | None = None,
               stream: dict[str, dict] | None = None) -> dict[str, dict]:
    """Per-ticker day change, consolidated volume and relative volume from the latest
    fresh quote (stream price when fresher). Stale quotes are left out."""
    adv = adv or {}
    stream = stream or {}
    out: dict[str, dict] = {}
    q = latest(quotes)
    for r in q.itertuples(index=False):
        if not (r.ts and r.ts == r.ts):
            continue
        local = pd.Timestamp(r.ts, unit="s", tz="UTC").tz_convert(ET)
        if local.date().isoformat() != today or not (r.prev_close and r.prev_close > 0):
            continue
        price, src = r.close, "quote"
        s = stream.get(r.ticker)
        if s and s.get("price") and (s.get("ts") or 0) > r.ts:
            price, src = float(s["price"]), "stream"
        minute = (local.hour * 60 + local.minute) - (9 * 60 + 30)
        exp = adv.get(r.ticker, 0.0) * expected_fraction(minute, curve)
        vol = None if r.volume != r.volume else float(r.volume)
        out[r.ticker] = {"ticker": r.ticker, "price": float(price), "price_source": src,
                         "ret": float(price / r.prev_close - 1.0), "volume": vol,
                         "rvol": (vol / exp) if (vol is not None and exp > 0) else None,
                         "quote_ts": float(r.ts)}
    return out
