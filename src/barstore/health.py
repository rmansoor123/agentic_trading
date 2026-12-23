"""Data health checks: catch a metric that silently breaks before it reaches the leads.

Every night the per-ticker tables are profiled column by column (dtype, rows, null and zero
rates, 5th/50th/95th percentiles). Today's profile is compared with the previous sessions'
(at least MIN_HISTORY of the last HISTORY), plus a few rules that need no history. Five
defects slipped through before this existed — `macd` stored as a dict, a renamed
`ma_cross` key, a broken `rs_spy` benchmark, `adx` crashing to NaN, `market_cap` read as
zero — each would trip a rule here.

Severity: "critical" stops the leads build (yesterday's leads stay up); "warn" is logged
and shown. A shift that is real is accepted with `scripts/check_health.py --accept`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HISTORY, MIN_HISTORY = 20, 5
NULL_JUMP_CRIT, NULL_JUMP_WARN = 0.25, 0.10
ZERO_JUMP_CRIT = 0.25
ROWS_DROP_CRIT = 0.30
SHIFT_WARN, SHIFT_CRIT = 0.75, 2.0      # median move, in units of the usual p05-p95 spread
MARKET_CAP_ZERO_CRIT = 0.20

PROFILE_COLUMNS = ["as_of", "table", "column", "dtype", "rows", "null_rate", "zero_rate",
                   "p05", "p50", "p95", "accepted"]


def profile(df: pd.DataFrame, table: str, as_of: str, skip=("ticker", "as_of", "date")) -> pd.DataFrame:
    rows = []
    n = len(df)
    for c in df.columns:
        if c in skip:
            continue
        s = df[c]
        kind = "numeric" if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s) \
            else "bool" if pd.api.types.is_bool_dtype(s) else "other"
        r = {"as_of": as_of, "table": table, "column": c, "dtype": kind, "rows": n,
             "null_rate": float(s.isna().mean()) if n else 1.0, "zero_rate": np.nan,
             "p05": np.nan, "p50": np.nan, "p95": np.nan, "accepted": False}
        if kind == "numeric" and n:
            v = s.astype("float64").replace([np.inf, -np.inf], np.nan).dropna()
            r["zero_rate"] = float((s == 0).mean())
            if len(v):
                r["p05"], r["p50"], r["p95"] = (float(x) for x in v.quantile([0.05, 0.5, 0.95]))
        rows.append(r)
    return pd.DataFrame(rows, columns=PROFILE_COLUMNS)


def _finding(sev, table, column, rule, detail):
    return {"severity": sev, "table": table, "column": column, "rule": rule, "detail": detail}


def absolute_rules(today: pd.DataFrame, numeric_expected: dict[str, set[str]],
                   market_cap_zero: float | None = None) -> list[dict]:
    """Rules that need no history."""
    out = []
    for r in today.itertuples():
        if r.column in numeric_expected.get(r.table, set()) and r.dtype != "numeric":
            out.append(_finding("critical", r.table, r.column, "not numeric",
                                f"expected numbers, got {r.dtype} values"))
    if market_cap_zero is not None and market_cap_zero > MARKET_CAP_ZERO_CRIT:
        out.append(_finding("critical", "securities", "market_cap", "zero market cap",
                            f"{market_cap_zero:.0%} of common stocks have market_cap 0 or missing"))
    return out


def compare(today: pd.DataFrame, history: pd.DataFrame) -> list[dict]:
    """Today's profile vs the previous sessions' (accepted shifts become the new normal)."""
    out = []
    if history.empty or today.empty:
        return out
    hist = history[history["as_of"] < today["as_of"].iloc[0]] if len(today) else history
    dates = sorted(hist["as_of"].unique())[-HISTORY:]
    hist = hist[hist["as_of"].isin(dates)]
    # an accepted day is the new normal for that column: compare only from it onward
    last_ok = hist[hist["accepted"]].groupby(["table", "column"])["as_of"].max()
    if len(last_ok):
        since = hist.merge(last_ok.rename("_since").reset_index(), on=["table", "column"],
                           how="left")["_since"]
        hist = hist[(since.isna() | (hist["as_of"].to_numpy() >= since.fillna("").to_numpy()))
                    .to_numpy()]
    g = hist.groupby(["table", "column"])
    base = g.agg(
        dtype=("dtype", lambda s: s.iloc[-1]), rows=("rows", "median"),
        null_rate=("null_rate", "median"), zero_rate=("zero_rate", "median"),
        p50=("p50", "median"), spread=("p95", "median"), lo=("p05", "median"),
        n=("as_of", "nunique"))
    enough = (base["n"] >= MIN_HISTORY) | base.index.isin(last_ok.index)
    base = base[enough]
    base["spread"] = base["spread"] - base["lo"]
    for r in today.itertuples():
        key = (r.table, r.column)
        if key not in base.index:
            continue
        b = base.loc[key]
        if r.dtype != b["dtype"]:
            out.append(_finding("critical", r.table, r.column, "type changed",
                                f"{b['dtype']} -> {r.dtype}"))
            continue
        if b["rows"] > 0 and r.rows < (1 - ROWS_DROP_CRIT) * b["rows"]:
            out.append(_finding("critical", r.table, r.column, "rows dropped",
                                f"{r.rows:,} rows vs usual {b['rows']:,.0f}"))
        jump = r.null_rate - b["null_rate"]
        if jump >= NULL_JUMP_CRIT:
            out.append(_finding("critical", r.table, r.column, "missing values jumped",
                                f"{r.null_rate:.0%} missing vs usual {b['null_rate']:.0%}"))
        elif jump >= NULL_JUMP_WARN:
            out.append(_finding("warn", r.table, r.column, "missing values rose",
                                f"{r.null_rate:.0%} missing vs usual {b['null_rate']:.0%}"))
        if r.dtype != "numeric":
            continue
        if pd.notna(r.zero_rate) and pd.notna(b["zero_rate"]) \
                and r.zero_rate - b["zero_rate"] >= ZERO_JUMP_CRIT:
            out.append(_finding("critical", r.table, r.column, "zeros jumped",
                                f"{r.zero_rate:.0%} zero vs usual {b['zero_rate']:.0%}"))
        if pd.notna(r.p50) and pd.notna(b["p50"]) and pd.notna(b["spread"]) and b["spread"] > 0:
            shift = abs(r.p50 - b["p50"]) / b["spread"]
            if shift >= SHIFT_CRIT:
                out.append(_finding("critical", r.table, r.column, "typical value moved",
                                    f"median {r.p50:.4g} vs usual {b['p50']:.4g}"))
            elif shift >= SHIFT_WARN:
                out.append(_finding("warn", r.table, r.column, "typical value moved",
                                    f"median {r.p50:.4g} vs usual {b['p50']:.4g}"))
    return out


def status(findings: list[dict]) -> str:
    if any(f["severity"] == "critical" for f in findings):
        return "critical"
    return "warn" if findings else "ok"
