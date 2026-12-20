"""Macro and industry lab (spec docs/superpowers/specs/2026-12-19-market-view-design.md, B).

Macro: each pre-registered input, standardised point-in-time (trailing 756-session z-score,
min 252, clipped to +/-3), times its declared orientation, times the index's forward return
= a timing return. Its t is the signal lab's pass_t (Newey-West, lag 3h, small-sample
shrink), so overlapping windows do not inflate confidence. Train and test are judged
separately; only TRAIN results choose what enters the composite.

Industries: one row per industry per date in the stock lab's own panel format, scored by
the stock lab's evaluate_signal (top fifth of industries vs the average industry).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.lab.evaluate import evaluate_signal
from barstore.lab.panel import market_regime, prepare_returns
from barstore.lab.registry import ALL_HORIZONS, Signal
from barstore.lab.verdict import PassBar, judge, pass_t
from barstore.macro.series import asof

TRAIN = ("2000-01-01", "2015-12-31")
TEST_START = "2016-01-01"
HORIZONS = (5, 21, 63)
Z_WINDOW, Z_MIN, Z_CLIP = 756, 252, 3.0
COMPOSITE_T = 2.0
RISK_ON, RISK_OFF = 0.5, -0.5

# name -> (orientation, description) — declared before any result was seen
MACRO_INPUTS: dict[str, tuple[int, str]] = {
    "trend": (1, "SPY / 200-day mean - 1"),
    "breadth_50": (1, "% of stocks above their 50-day mean"),
    "breadth_200": (1, "% above the 200-day mean"),
    "nh_nl": (1, "10-day mean of (new highs - new lows) / stocks"),
    "vix_level": (1, "VIX (fear premium)"),
    "vix_change": (-1, "VIX 21-session change"),
    "credit_level": (1, "high-yield spread (Baa spread when its history is short)"),
    "credit_change": (-1, "21-session change of that spread"),
    "credit_etf": (1, "63-session change of log(HYG/IEF)"),
    "curve": (1, "10y - 3m Treasury curve"),
    "rates_10y_change": (-1, "10y yield 63-session change"),
    "rates_2y_change": (-1, "2y yield 63-session change"),
    "dollar_change": (-1, "dollar 63-session log change"),
    "oil_change": (-1, "WTI 63-session log change"),
    "nfci": (-1, "Chicago Fed financial conditions"),
    "claims_change": (-1, "log(4-week / 26-week mean) of jobless claims"),
    "breakeven_change": (1, "10y breakeven 63-session change"),
    # free positioning data, declared 2026-12-19 before any result (flow-sources spec §2)
    "dix": (1, "SqueezeMetrics dark-pool index, 5-session mean"),
    "gex": (-1, "SqueezeMetrics dealer gamma exposure (low gamma = more upside)"),
    "cot_levfund": (-1, "leveraged funds' net E-mini S&P position / open interest (crowding)"),
    "cot_assetmgr_change": (1, "13-week change in asset managers' net E-mini position / OI"),
}
# inputs added after the Market View spec: they enter the composite only by qualifying on
# train, never through the "none qualified -> average everything" fallback
LATE_INPUTS = {"dix", "gex", "cot_levfund", "cot_assetmgr_change"}


def dollar_series(ser: pd.DataFrame, idx) -> pd.Series:
    """The broad dollar (FRED, 2006+) when it covers the training start, else the ICE
    dollar index (EODHD, 1980+) — never a splice of the two, whose levels differ."""
    dol = asof(ser, "DOLLAR", idx)
    first = dol.first_valid_index()
    if first is None or first > TRAIN[0]:
        dxy = asof(ser, "DXY", idx)
        if dxy.notna().any():
            return dxy
    return dol


def credit_series(ser: pd.DataFrame, idx) -> pd.Series:
    """The high-yield spread when it covers the training start, else the Baa spread (FRED
    keeps only ~3 years of the ICE high-yield index) — never a splice of the two, whose
    levels differ."""
    hy = asof(ser, "HY_OAS", idx)
    first = hy.first_valid_index()
    if first is None or first > TRAIN[0]:
        baa = asof(ser, "BAA_SPREAD", idx)
        if baa.notna().any():
            return baa
    return hy


def zscore(x: pd.Series) -> pd.Series:
    m = x.rolling(Z_WINDOW, min_periods=Z_MIN).mean()
    s = x.rolling(Z_WINDOW, min_periods=Z_MIN).std()
    return ((x - m) / s.replace(0, np.nan)).clip(-Z_CLIP, Z_CLIP)


def _weekly_transform(ser: pd.DataFrame, sid: str, fn) -> pd.DataFrame:
    s = ser[ser["series"] == sid].sort_values("date").copy()
    s["value"] = fn(s["value"].astype("float64"))
    return s.dropna(subset=["value"])


def macro_inputs(dates, spy_close: pd.Series, breadth: pd.DataFrame | None,
                 ser: pd.DataFrame, hyg_ief: pd.Series | None = None) -> pd.DataFrame:
    """Raw (unstandardised) inputs, one row per date, each known at that date's close."""
    idx = pd.Index(sorted(dates))
    out = pd.DataFrame(index=idx)
    spy = spy_close.reindex(idx)
    out["trend"] = spy / spy.rolling(200, min_periods=200).mean() - 1.0
    if breadth is not None and not breadth.empty:
        b = breadth.set_index("date").reindex(idx)
        out["breadth_50"] = b["pct_above_50"]
        out["breadth_200"] = b["pct_above_200"]
        out["nh_nl"] = b["nh_nl"].rolling(10, min_periods=5).mean()
    v = lambda sid: asof(ser, sid, idx)                                   # noqa: E731
    vix = v("VIX")
    out["vix_level"] = vix
    out["vix_change"] = vix - vix.shift(21)
    credit = credit_series(ser, idx)
    out["credit_level"] = credit
    out["credit_change"] = credit - credit.shift(21)
    if hyg_ief is not None:
        lr = np.log(hyg_ief.reindex(idx))
        out["credit_etf"] = lr - lr.shift(63)
    out["curve"] = v("CURVE_10Y3M")
    out["rates_10y_change"] = v("UST10Y") - v("UST10Y").shift(63)
    out["rates_2y_change"] = v("UST2Y") - v("UST2Y").shift(63)
    dol = dollar_series(ser, idx)
    out["dollar_change"] = np.log(dol) - np.log(dol.shift(63))
    oil = v("OIL")
    out["oil_change"] = np.log(oil.where(oil > 0)) - np.log(oil.where(oil > 0).shift(63))
    out["nfci"] = v("NFCI")
    claims = _weekly_transform(ser, "CLAIMS", lambda x: np.log(
        x.rolling(4, min_periods=4).mean() / x.rolling(26, min_periods=26).mean()))
    out["claims_change"] = asof(claims.assign(series="X"), "X", idx) if not claims.empty \
        else np.nan
    be = v("BREAKEVEN_10Y")
    out["breakeven_change"] = be - be.shift(63)
    out["dix"] = v("DIX").rolling(5, min_periods=5).mean()
    out["gex"] = v("GEX")
    out["cot_levfund"] = v("COT_ES_LEVFUND_NET")
    am = v("COT_ES_ASSETMGR_NET")
    out["cot_assetmgr_change"] = am - am.shift(63)
    return out.reindex(columns=list(MACRO_INPUTS))


def index_forward(bars: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """Forward return entering at the next open, exiting at the close h sessions later."""
    b = bars.drop_duplicates("date").sort_values("date").set_index("date")
    entry = b["open"].shift(-1)
    return pd.DataFrame({h: b["close"].shift(-h) / entry - 1.0 for h in horizons})


@dataclass
class InputResult:
    input: str
    target: str
    horizon: int
    orientation: int
    n_train: int
    t_train: float
    mean_train: float
    n_test: int
    t_test: float
    mean_test: float
    passed_full: bool
    reasons: str


def _t(x: pd.Series, h: int) -> tuple[int, float, float]:
    x = x.dropna()
    if len(x) < 100:
        return len(x), float("nan"), float("nan")
    return len(x), float(pass_t(x, h)), float(x.mean())


def evaluate_inputs(z: pd.DataFrame, fwd: dict[str, pd.DataFrame], regime: pd.Series,
                    bar: PassBar = PassBar()) -> pd.DataFrame:
    rows = []
    tr = (z.index >= TRAIN[0]) & (z.index <= TRAIN[1])
    te = z.index >= TEST_START
    for name, (o, _) in MACRO_INPUTS.items():
        if name not in z.columns:
            continue
        for target, f in fwd.items():
            for h in HORIZONS:
                x = o * z[name] * f[h].reindex(z.index)
                n1, t1, m1 = _t(x[tr], h)
                n2, t2, m2 = _t(x[te], h)
                full = x[z.index >= TRAIN[0]].dropna()
                if len(full) >= 500:
                    v = judge(full, h, regime, bar)
                    passed, reasons = v.passed, "; ".join(v.reasons)
                else:
                    passed, reasons = False, f"only {len(full)} dates with data"
                rows.append(InputResult(name, target, h, o, n1, t1, m1, n2, t2, m2,
                                        passed, reasons).__dict__)
    return pd.DataFrame(rows)


def composite(z: pd.DataFrame, results: pd.DataFrame) -> tuple[pd.Series, list[str]]:
    sel = results[(results["target"] == "SPY") & (results["horizon"] == 21)
                  & (results["t_train"] >= COMPOSITE_T)]["input"].tolist()
    use = sel or [c for c in MACRO_INPUTS if c in z.columns and c not in LATE_INPUTS]
    oriented = pd.DataFrame({c: MACRO_INPUTS[c][0] * z[c] for c in use})
    return oriented.mean(axis=1, skipna=True), sel


def label(score: pd.Series) -> pd.Series:
    lab = pd.Series("neutral", index=score.index, dtype=object)
    lab[score >= RISK_ON] = "risk-on"
    lab[score <= RISK_OFF] = "risk-off"
    return lab.where(score.notna())


def regime_odds(labels: pd.Series, fwd: pd.DataFrame, start: str = TEST_START) -> pd.DataFrame:
    rows = []
    keep = labels.index >= start
    for h in HORIZONS:
        f = fwd[h].reindex(labels.index)
        for lab in ("risk-on", "neutral", "risk-off"):
            m = keep & (labels == lab) & f.notna()
            x = f[m]
            rows.append({"horizon": h, "regime": lab, "n": int(m.sum()),
                         "p_up": float((x > 0).mean()) if len(x) else float("nan"),
                         "mean": float(x.mean()) if len(x) else float("nan")})
        x = f[keep & f.notna()]
        rows.append({"horizon": h, "regime": "all", "n": len(x),
                     "p_up": float((x > 0).mean()), "mean": float(x.mean())})
    return pd.DataFrame(rows)


# ---- industries ------------------------------------------------------------------------

INDUSTRY_SIGNALS = [
    Signal("ind_mom_3_1", "relative", 1, "ind_mom_3_1", "industry momentum t-63..t-21"),
    Signal("ind_mom_6_1", "relative", 1, "ind_mom_6_1", "industry momentum t-126..t-21 "
           "(Moskowitz & Grinblatt 1999)"),
    Signal("ind_mom_12_1", "relative", 1, "ind_mom_12_1", "industry momentum t-252..t-21"),
    Signal("ind_breadth", "relative", 1, "ind_breadth", "% of members above their 50-day mean"),
    Signal("ind_macro_fit", "relative", 1, "ind_macro_fit",
           "industry's rate/oil/dollar sensitivity x current macro direction"),
]
FACTOR_SERIES = {"rates": "UST10Y", "oil": "OIL", "dollar": "DOLLAR"}


def factor_changes(ser: pd.DataFrame, dates) -> pd.DataFrame:
    """Daily change of each factor (as usable on each date) and its standardised trailing
    63-session change."""
    idx = pd.Index(sorted(dates))
    out = {}
    for k, sid in FACTOR_SERIES.items():
        v = dollar_series(ser, idx) if k == "dollar" else asof(ser, sid, idx)
        if k == "rates":
            d1, d63 = v.diff(), v - v.shift(63)
        else:
            lv = np.log(v.where(v > 0))
            d1, d63 = lv.diff(), lv - lv.shift(63)
        out[f"d_{k}"] = d1
        out[f"z_{k}"] = zscore(d63)
    return pd.DataFrame(out, index=idx)


def industry_panel(ind: pd.DataFrame, factors: pd.DataFrame | None,
                   horizons=ALL_HORIZONS) -> pd.DataFrame:
    """Rows (ticker=industry, date) with the industry signals and forward returns entered
    one session after the signal (an index has no open: the next close is the entry)."""
    x = ind[ind["level"] == "industry"].sort_values(["group", "date"]).reset_index(drop=True)
    lvl = x["index_ew"].where(x["n"] >= 5)
    g = lambda s: s.groupby(x["group"], sort=False)                       # noqa: E731
    sh = lambda k: g(lvl).shift(k)                                       # noqa: E731
    p = pd.DataFrame({"ticker": x["group"], "date": x["date"]})
    p["ind_mom_3_1"] = sh(21) / sh(63) - 1.0
    p["ind_mom_6_1"] = sh(21) / sh(126) - 1.0
    p["ind_mom_12_1"] = sh(21) / sh(252) - 1.0
    p["ind_breadth"] = x["breadth_50"]
    entry = sh(-1)
    for h in horizons:
        p[f"fwd_{h}d"] = sh(-1 - h) / entry - 1.0
    p["ind_macro_fit"] = np.nan
    if factors is not None:
        r = x["ret_ew"].where(x["n"] >= 5)
        f = factors.reindex(x["date"].to_numpy())
        fit = pd.Series(0.0, index=x.index)
        have = pd.Series(False, index=x.index)
        for k in FACTOR_SERIES:
            d = pd.Series(f[f"d_{k}"].to_numpy(), index=x.index)
            zk = pd.Series(f[f"z_{k}"].to_numpy(), index=x.index)
            both = r.notna() & d.notna()
            rr, dd = r.where(both), d.where(both)
            roll = lambda s: g(s).transform(                                # noqa: E731
                lambda v: v.rolling(252, min_periods=126).mean())
            cov = roll(rr * dd) - roll(rr) * roll(dd)
            var = roll(dd * dd) - roll(dd) ** 2
            beta = cov / var.replace(0, np.nan)
            term = beta * zk
            fit = fit + term.fillna(0.0)
            have = have | term.notna()
        p["ind_macro_fit"] = fit.where(have)
    return p


def evaluate_industries(panel: pd.DataFrame, regime: pd.Series,
                        bar: PassBar = PassBar()) -> pd.DataFrame:
    p = prepare_returns(panel.copy(), ALL_HORIZONS)
    p["regime"] = p["date"].map(regime)
    rows = []
    for sig in INDUSTRY_SIGNALS:
        rows.extend(evaluate_signal(p, sig, p.groupby("date")["regime"].first(), bar))
    return pd.DataFrame(rows)


def spy_regime(spy_bars: pd.DataFrame) -> pd.Series:
    return market_regime(spy_bars)
