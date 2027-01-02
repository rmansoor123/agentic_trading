"""What can go wrong with a short, in numbers, and whether the shares can be had. Nothing is known from a lender here: the borrow status is a guess from short interest and trading, and is always called one. An unknown status is never treated as available.
Four things are never mixed: a stock somebody would like to sell short, one whose shares can probably be borrowed, a fill in a simulation, and a position in a simulated account."""
from __future__ import annotations

import numpy as np

from barstore.book.account import Limits
from barstore.lab import execution as X

LIKELY, UNKNOWN, HARD = "probably easy, not confirmed", "unknown", "probably hard"
STATUS = {X.EASY: LIKELY, X.UNKNOWN: UNKNOWN, X.HARD: HARD}
LIM, ACCOUNT, ORDER_SHARE = Limits(), 200_000.0, .01
JUMPY, CROWDED_DAYS, CROWDED, RUN = .20, 5.0, .15, .50
# worst single shorts in our tests: 5.51 times the stake on the practice short list of today, 8.6 times on its older test (DECISIONS 2026-12-25), over nine times on jumps without a story (DECISIONS, trending with news)
NO_LIMIT = "A short has no largest loss. In our tests the worst single short lost over nine times what was put in; on today's practice list the worst lost 551%."
BASIS = "a guess from short interest and dollars traded; no lender was asked"


def _n(v):
    return None if v is None or not np.isfinite(v) else float(v)


def look(f: dict, hold: int | None = 5, stop: float | None = None, past_worst: float | None = None, account: float = ACCOUNT) -> dict:
    """f: facts of the stock (facts()); hold: sessions; stop: share above the entry; past_worst: the worst trade on record of this very strategy, as a share of the stake (negative)."""
    si, dollars = _n(f.get("si")), _n(f.get("dollars"))
    code = X.HARD if (si is not None and si >= X.CROWDED) else X.UNKNOWN if dollars is None or si is None else int(X.availability(si, dollars))
    status = STATUS[code]
    d = dollars or 0.0
    usual, hard = float(X.borrow_rate(np.nan if si is None else si, d)), float(np.maximum(X.HARD_CASE[code], X.borrow_rate(np.nan if si is None else si, d)))
    size = LIM.short * account
    most = ORDER_SHARE * d
    gap, run5, jumps, halted, cover = (_n(f.get(k)) for k in ("gap_up", "up_5", "jumps", "no_price", "days_to_cover"))
    squeeze = [w for w in (si is not None and si >= CROWDED and f"{si:.0%} of its shares are sold short already", cover is not None and cover >= CROWDED_DAYS and f"it would take {cover:.0f} days of trading to buy them back", _n(f.get("rose_5")) is not None and f["rose_5"] >= RUN and f"it rose {f['rose_5']:.0%} in five sessions") if w]
    # the loss to expect when it goes wrong: the worst of what this stock did in a year and of what this strategy has met. The record of all shorts is kept beside it
    own = [x for x in (gap, run5) if x is not None]
    stressed = max([*own, *([-past_worst] if past_worst is not None else [])], default=None)
    no = [w for w in (d < LIM.dollars and f"it trades less than ${LIM.dollars / 1e6:.0f}M a day", code == X.HARD and "the shares are probably hard to borrow", code == X.UNKNOWN and "nobody knows whether the shares can be borrowed", f.get("doubt") and "its recent prices cannot be trusted") if w]
    return {"status": status, "confirmed": False, "basis": BASIS, "fee_year": round(usual, 4), "fee_year_hard": round(hard, 4), "fee_trade": round(usual * (hold or 0) / X.YEAR, 5) if hold else None, "short_interest": si, "days_to_cover": cover,
            "recall": "A lender may call the shares back at any time; the trade then ends at the price of that day." + (" Likelier here, because few are left to lend." if code == X.HARD else ""), "feasible": not no, "why_not": no,
            "order_limit": round(most, 0), "fits": bool(size <= most), "position_limit": LIM.short, "sector_limit": LIM.sector,
            "gap_up": gap, "jumps": None if jumps is None else int(jumps), "no_price": None if halted is None else int(halted), "worst_5": run5, "squeeze": squeeze,
            "stop": None if stop is None else f"The stop at +{stop:.0%} is an order, not a limit on the loss." + (f" The largest jump between a close and the next open this year was {gap:.0%}." if gap is not None else " How far this stock has jumped over a night is not known."),
            "stressed": None if stressed is None else -round(stressed, 4), "stressed_account": None if stressed is None else -round(stressed * LIM.short, 4), "no_limit": NO_LIMIT}


def counts(rows: list[dict], fills: int | None, held: int | None) -> dict:
    """rows: the shorts of an evening with their `borrow`. A stock counts once."""
    one = {}
    for r in rows:
        one.setdefault(r["ticker"], r["borrow"])
    by = lambda s: sum(b["status"] == s for b in one.values())
    return {"identified": len(one), "probably_easy": by(LIKELY), "unknown": by(UNKNOWN), "hard": by(HARD), "confirmed": sum(bool(b["confirmed"]) for b in one.values()), "feasible": sum(b["feasible"] for b in one.values()), "modeled_fills": fills, "paper_positions": held, "real_positions": 0}


def facts(data, tickers, as_of: str, back: int = 380) -> dict[str, dict]:
    """What the checks need about each stock, as known on the evening: {ticker: {name, sector, industry, cap, dollars, vol_21, close, si, days_to_cover, gap_up, up_5, rose_5, jumps, no_price}}. Gaps are measured on prices corrected for splits."""
    from pathlib import Path

    import pandas as pd

    from barstore.adjust.engine import adjust_bars
    tickers, data = sorted(set(tickers)), Path(data)
    start = (pd.Timestamp(as_of) - pd.Timedelta(days=back)).strftime("%Y-%m-%d")
    b = pd.read_parquet(data / "bars.parquet", columns=["ticker", "date", "open", "high", "low", "close", "volume"], filters=[("date", ">=", start), ("date", "<=", as_of), ("ticker", "in", [*tickers, "SPY"])])
    b = b.assign(date=b["date"].astype(str)).drop_duplicates(["ticker", "date"], keep="last")
    acts = pd.read_parquet(data / "corporate_actions.parquet") if (data / "corporate_actions.parquet").exists() else pd.DataFrame(columns=["ticker", "ex_date", "type"])
    acts = acts[acts["ticker"].isin(tickers) & acts["type"].eq("split") & (acts["ex_date"].astype(str) >= start) & (acts["ex_date"].astype(str) <= as_of)]
    b["paid"] = b["close"] * b["volume"]                                     # dollars of the day, at the prices of the day
    b = pd.concat([b[~b["ticker"].isin(acts["ticker"])], *(adjust_bars(b[b["ticker"] == t], g, as_of) for t, g in acts.groupby("ticker"))], ignore_index=True)
    days = sorted(b.loc[b["ticker"].eq("SPY"), "date"] if b["ticker"].eq("SPY").any() else b["date"].unique())[-253:]
    wide = {k: b.pivot_table(index="date", columns="ticker", values=k, aggfunc="last").reindex(days) for k in ("open", "close", "paid")}
    o, c, v = (wide[k] for k in ("open", "close", "paid"))
    full = c.ffill()
    r, gap, five = full.pct_change(fill_method=None), o / full.shift(1) - 1, full / full.shift(5) - 1
    listed = full.notna()
    secs = pd.read_parquet(Path(data, "securities.parquet")).drop_duplicates("ticker").set_index("ticker")
    si = Path(data, "flow/short_interest.parquet")
    s = pd.read_parquet(si, columns=["settlement_date", "available_from", "ticker", "short_interest", "finra_days_to_cover"], filters=[("ticker", "in", tickers), ("settlement_date", ">=", start)]) if si.exists() else pd.DataFrame(columns=["settlement_date", "available_from", "ticker", "short_interest", "finra_days_to_cover"])
    s = s[s["available_from"].astype(str) <= as_of].sort_values("settlement_date").drop_duplicates("ticker", keep="last").set_index("ticker")
    out = {}
    for t in tickers:
        m = secs.loc[t] if t in secs.index else {}
        x = {"name": m.get("name"), "sector": m.get("sector") or None, "industry": m.get("industry") or None, "cap": _n(m.get("market_cap")) or None}
        if t in c and listed[t].any():
            on = listed[t]
            shares = _n(m.get("shares_outstanding"))
            held = _n(float(s["short_interest"].get(t))) if t in s.index else None
            x |= {"close": _n(full[t].iloc[-1]), "last_price": str(c[t].last_valid_index()), "dollars": _n(v[t].tail(20).median()), "vol_21": _n(r[t].tail(21).std()), "gap_up": _n(gap[t].max()), "gap_down": _n(gap[t].min()), "up_5": _n(five[t].max()), "down_5": _n(five[t].min()), "rose_5": _n(five[t].iloc[-1]), "jumps": int((gap[t] >= JUMPY).sum()),
                  "no_price": int((on & c[t].isna()).sum()), "sessions": int(on.sum()), "si": held / shares if held is not None and shares else None, "days_to_cover": _n(s["finra_days_to_cover"].get(t)) if t in s.index else None}
        out[t] = x
    return out
