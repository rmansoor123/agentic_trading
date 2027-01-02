"""What the evening option chains can tell, and how long they have been kept. Schwab gives no history: everything starts with our first snapshot, so changes and comparisons with a stock's own past come only as days add up.
None of this says who bought or why. Many calls traded is not a bullish sign here, and nobody's position is claimed."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ENOUGH, BASE = 60, 20                                   # evenings before anything is tested; evenings before "unusual" means something
FIELDS = {
    "pc_volume": ("Put volume against call volume", "available"), "pc_oi": ("Open puts against open calls", "available"), "oi_change": ("Change of open contracts since the evening before", "available where both evenings have them"), "unusual": ("Volume against the stock's own usual volume", f"not before {BASE} evenings"),
    "iv": ("Implied volatility near the money, about a month out", "available"), "iv_change": ("Its change since the evening before", "available"), "move": ("Move the options price in until the nearest expiry, from the price of a call and a put at the money", "available where both have a bid and an ask"),
    "skew": ("How much more puts cost than calls", "available"), "term": ("Implied volatility of the later month against the nearer one", "available where there are two expiries"), "divergence": ("Options and shares moving apart", "not tested; shown as the change of skew beside the change of the price"),
    "dealers": ("Positions of dealers or institutions", "not possible with this data"), "flow": ("Who started a trade, buyer or seller", "not possible with this data"),
}


def days(data) -> list[str]:
    d = Path(data, "options/chains")
    return sorted(f.stem[:10] for f in d.glob("*.parquet")) if d.is_dir() else []


def _mid(x: pd.DataFrame) -> pd.Series:
    return ((x["bid"] + x["ask"]) / 2).where((x["bid"] > 0) & (x["ask"] >= x["bid"]))


def measures(chain: pd.DataFrame, close: pd.Series) -> pd.DataFrame:
    """One row a stock from one evening's chain. chain: underlying, expiry, strike, right or type ("C"/"P"), bid, ask, iv, volume, oi. close: the stock's price that evening."""
    x = chain.assign(px=chain["underlying"].map(close))
    x = x[x["px"] > 0]
    x = x.assign(mid=_mid(x), away=(x["strike"] / x["px"] - 1).abs(), left=(pd.to_datetime(x["expiry"]) - pd.to_datetime(x["date"])).dt.days)
    x = x[x["left"] >= 2]
    g = x.groupby(["underlying", "type"])[["volume", "oi"]].sum().unstack("type")
    out = pd.DataFrame({"volume": g["volume"].sum(axis=1), "oi": g["oi"].sum(axis=1), "pc_volume": g["volume"].get("P") / g["volume"].get("C").where(g["volume"].get("C") > 0), "pc_oi": g["oi"].get("P") / g["oi"].get("C").where(g["oi"].get("C") > 0)})
    near = x[x["away"] <= .025]
    by = near.groupby(["underlying", "left"])["iv"].median().where(lambda v: v > 0).dropna().reset_index()
    pick = lambda want: by.assign(d=(by["left"] - want).abs()).sort_values(["underlying", "d"]).drop_duplicates("underlying").set_index("underlying")
    if len(by):
        a = pick(30)
        out["iv"], out["iv_days"] = a["iv"], a["left"]
        by = by.sort_values(["underlying", "left"])
        first, last = by.drop_duplicates("underlying").set_index("underlying"), by.drop_duplicates("underlying", keep="last").set_index("underlying")
        out["term"] = (last["iv"] / first["iv"] - 1).where(last["left"] > first["left"] + 7)
    s = x.dropna(subset=["mid"]).sort_values(["underlying", "left", "away"])
    s = s[s["left"] == s.groupby("underlying")["left"].transform("min")]
    both = s.pivot_table(index=["underlying", "strike"], columns="type", values="mid", aggfunc="first").dropna().reset_index()
    if len(both):
        both["px"] = both["underlying"].map(close)
        both = both.assign(away=(both["strike"] / both["px"] - 1).abs()).sort_values(["underlying", "away"]).drop_duplicates("underlying").set_index("underlying")
        both = both[both["away"] <= .025]
        out["move"], out["move_days"] = (both["C"] + both["P"]) / both["px"], s.drop_duplicates("underlying").set_index("underlying")["left"]
    return out


def evening(data, day: str) -> pd.DataFrame | None:
    """The measures of one evening with the changes since the one before, if that was the session before."""
    from barstore import plan as PL
    have = days(data)
    if day not in have:
        return None
    got = {}
    for d in [x for x in (have[have.index(day) - 1] if have.index(day) else None, day) if x]:
        c = pd.read_parquet(Path(data, f"options/chains/{d}.parquet"))
        c = c.rename(columns={k: v for k, v in {"put_call": "type", "right": "type", "open_interest": "oi", "expiration": "expiry"}.items() if k in c})
        c["type"] = c["type"].astype(str).str[0].str.upper()
        b = pd.read_parquet(Path(data, "bars.parquet"), columns=["ticker", "date", "close"], filters=[("date", "==", d)])
        c["iv"] = c["iv"].where(c["iv"] > 0) / 100                                     # the vendor writes percent
        got[d] = measures(c.assign(date=d), b.drop_duplicates("ticker").set_index("ticker")["close"])
    x = got[day]
    was = [d for d in got if d != day]
    if was and PL.sessions_after(was[0], 1) == day:
        y = got[was[0]].reindex(x.index)
        x["iv_change"] = x["iv"] - y["iv"]
    s = Path(data, "options/summary.parquet")
    if s.exists():
        z = pd.read_parquet(s)
        z = z[z["date"].astype(str) == day].drop_duplicates("underlying").set_index("underlying")
        x["skew"], x["late"] = z["skew"].reindex(x.index), z["late"].reindex(x.index)
    oi = [f.stem[:10] for f in sorted(Path(data, "options/oi").glob("*.parquet"))] if Path(data, "options/oi").is_dir() else []
    x.attrs["oi_days"] = oi
    return x


_kept: dict = {}


def latest(data, day: str) -> dict[str, dict]:
    """{ticker: {says, ...}} for the evening; empty when there is no snapshot of it."""
    k = (str(data), day)
    if k not in _kept:
        x = evening(data, day)
        out = {}
        for t, r in (x.iterrows() if x is not None else ()):
            f = lambda c: None if c not in r or r[c] is None or not np.isfinite(float(r[c])) else float(r[c])
            m, iv = f("move"), f("iv")
            if m is None and iv is None:
                continue
            out[t] = {c: f(c) for c in ("pc_volume", "pc_oi", "iv", "iv_change", "move", "move_days", "skew", "term")} | {"says": (f"options price in a move of about {m:.1%} within {f('move_days'):.0f} days" if m is not None else f"options imply {iv:.0%} swings a year") + ", either way"}
        _kept[k] = out
    return _kept[k]


def _missed(have: list) -> list:
    """Sessions between the first and the last evening that were not kept. Lost for good: nobody sells them to us."""
    from barstore.registry import fresh
    return fresh._gaps(have)


def coverage(data) -> dict:
    have = days(data)
    from barstore.schwab import snapshots
    st = snapshots.report(str(data))
    return {"evenings": len(have), "first": have[0] if have else None, "last": have[-1] if have else None, "stocks": st.get("underlyings"), "missed": _missed(have), "taken": "once a day, about 35 minutes before the close (the day's volume is then not complete)", "open_contracts": "as of the morning of that day", "needed": ENOUGH, "testable": len(have) >= ENOUGH,
            "fields": [{"key": k, "name": a, "state": b} for k, (a, b) in FIELDS.items()], "never": "No statement about dealers, institutions or who started a trade: the chains do not show it."}
