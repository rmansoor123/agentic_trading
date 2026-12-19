import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from barstore.intraday_lab import data, evaluate, sim, strategies

ET = ZoneInfo("America/New_York")


def _bars(day: str, minutes=range(390), price=100.0, start="09:30", volume=1000.0,
          extra: dict | None = None) -> pd.DataFrame:
    """1-minute bars for one ET day, labelled by start minute, as UTC epoch seconds."""
    h, m = map(int, start.split(":"))
    t0 = dt.datetime.fromisoformat(day).replace(hour=h, minute=m, tzinfo=ET)
    rows = []
    for k in minutes:
        ts = int((t0 + dt.timedelta(minutes=k)).timestamp())
        p = price
        rows.append({"timestamp": ts, "open": p, "high": p, "low": p, "close": p,
                     "volume": volume})
    df = pd.DataFrame(rows)
    for (k, col), v in (extra or {}).items():
        df.loc[k, col] = v
    return df


def _frame(*days) -> pd.DataFrame:
    return pd.concat(days, ignore_index=True)


# ---- data ---------------------------------------------------------------------------

def test_session_slicing_is_dst_correct():
    winter = _bars("2025-01-15", extra={(0, "open"): 101.0})
    summer = _bars("2025-07-15", extra={(0, "open"): 102.0})
    pre = _bars("2025-07-15", minutes=range(30), start="09:00", price=50.0)   # pre-market
    s = data.build_sessions("X", _frame(winter, pre, summer), splits=[])
    assert [str(d) for d in s.days] == ["2025-01-15", "2025-07-15"]
    assert s.O[0, 0] == 101.0 and s.O[1, 0] == 102.0     # 09:30 ET is bar 0 in both
    assert s.C.shape == (2, 390)
    assert s.pm_vol[1] == 30 * 1000.0                  # pre-market volume kept apart


def test_short_days_dropped_and_prev_close_spans_them():
    d1 = _bars("2025-11-26", price=100.0)
    half = _bars("2025-11-28", minutes=range(210), price=110.0)   # half-day: dropped
    d3 = _bars("2025-12-01", price=120.0)
    s = data.build_sessions("X", _frame(d1, half, d3), splits=[])
    assert [str(d) for d in s.days] == ["2025-11-26", "2025-12-01"]
    assert s.prev_close[1] == 110.0                     # the half-day's close


def test_split_adjustment_divides_earlier_prices():
    a = _bars("2024-06-07", price=1200.0)
    b = _bars("2024-06-10", price=121.0)
    s = data.build_sessions("X", _frame(a, b), splits=[(dt.date(2024, 6, 10), 10.0)])
    assert s.C[0, -1] == pytest.approx(120.0)
    assert s.prev_close[1] == pytest.approx(120.0)
    assert s.V[0, 0] == pytest.approx(10_000.0)


# ---- simulator ----------------------------------------------------------------------

def _one_day(o, h, l, c):
    n = len(o)
    S = data.Sessions.from_arrays("X", [dt.date(2025, 1, 2)], *(np.array([x], float) for x in (o, h, l, c)),
                                  V=np.ones((1, n)))
    return S


def test_stop_wins_when_bar_touches_both():
    S = _one_day([100, 100, 100], [100, 103, 100], [100, 97, 100], [100, 100, 100])
    t = sim.run(S, 0, entry_m=1, side=1, stop=98.0, target=102.0, exit_m=2)
    assert t.reason == "stop" and t.exit_px == 98.0
    assert t.ret == pytest.approx(-0.02) and t.r == pytest.approx(-1.0)


def test_target_and_close_exits():
    S = _one_day([100, 100, 101], [100, 100, 103], [100, 99.5, 100.5], [100, 100, 101])
    assert sim.run(S, 0, 1, 1, stop=98.0, target=102.0, exit_m=2).reason == "target"
    t = sim.run(S, 0, 1, -1, stop=None, target=None, exit_m=2)
    assert t.reason == "time" and t.ret == pytest.approx(-0.01)


def test_stop_gapped_through_fills_at_open():
    S = _one_day([100, 100, 95], [100, 100, 95], [100, 99.5, 94], [100, 100, 95])
    t = sim.run(S, 0, 1, 1, stop=98.0, target=None, exit_m=2)
    assert t.exit_px == 95.0


# ---- no lookahead -------------------------------------------------------------------

def test_orb_enters_on_bar_after_the_breakout_close():
    n = 390
    o = np.full(n, 100.0); h = o.copy(); l = o.copy(); c = o.copy()
    h[:5] = 101.0; l[:5] = 99.0                         # 5-minute opening range 99-101
    c[40] = 102.0; h[40] = 102.0                        # first close above at bar 40
    o[41] = 105.0                                       # the next bar opens far higher
    S = _one_day(o, h, l, c)
    trades = strategies.orb(S, or_min=5, rvol_min=None, target_r=None)
    assert len(trades) == 1
    tr = trades[0]
    assert tr.entry_m == 41 and tr.side == 1 and tr.entry_px == 105.0 and tr.stop == 99.0


def test_gap_signal_enters_at_0931():
    o = np.full(390, 103.0); c = o.copy()
    S = _one_day(o, o, o, c)
    S.prev_close = np.array([100.0])
    trades = strategies.gap(S, lo=0.02, hi=0.04, mode="fade", confirm=0)
    assert len(trades) == 1 and trades[0].entry_m == 1 and trades[0].side == -1


# ---- evaluation ---------------------------------------------------------------------

def test_day_aggregated_t_counts_days_not_trades():
    df = pd.DataFrame({"day": [dt.date(2025, 1, d) for d in (2, 2, 2, 3, 6)],
                       "ret": [0.01, 0.01, 0.01, -0.01, 0.02]})
    daily = np.array([0.01, -0.01, 0.02])
    expect = daily.mean() / (daily.std(ddof=1) / np.sqrt(3))
    assert evaluate.day_t(df) == pytest.approx(expect)


def test_train_test_split():
    days = pd.Series([dt.date(2024, 12, 31), dt.date(2025, 1, 2)])
    assert list(evaluate.period_of(days)) == ["train", "test"]


def test_verdict_requires_every_test():
    ok = dict(t=3.5, up=0.001, down=0.0005, halves_pos=3, halves=4, edge=0.0002, days=200)
    assert evaluate.passes(ok)
    for k, v in [("t", 2.9), ("up", -1e-5), ("down", -1e-5), ("halves_pos", 2), ("edge", -1e-6)]:
        assert not evaluate.passes({**ok, k: v})


def test_rel_strength_and_momentum_enter_after_the_signal_bar():
    n = 390
    o = np.full(n, 100.0); c = o.copy()
    c[29:] = 103.0; o[30:] = 103.0                   # +3% by 10:00
    S = _one_day(o, np.maximum(o, c), np.minimum(o, c), c)
    S.prev_close = np.array([100.0])
    E = _one_day(np.full(n, 50.0), np.full(n, 50.0), np.full(n, 50.0), np.full(n, 50.0))
    E.prev_close = np.array([50.0])
    t = strategies.rel_strength(S, E, t_bar=29, thr=0.02, mode="revert")
    assert len(t) == 1 and t[0].entry_m == 30 and t[0].side == -1
    m = strategies.momentum(S, thr=0.01, need_r12=False)
    assert len(m) == 1 and m[0].entry_m == 360 and m[0].side == 1 and m[0].exit_m == 389


def test_reversal_short_next_close_exit():
    days = [dt.date(2025, 1, 2), dt.date(2025, 1, 3)]
    a = np.full((2, 390), 100.0); a[1] = 90.0
    S = data.Sessions.from_arrays("X", days, a, a, a, a, V=np.ones((2, 390)))
    S.prev_close = np.array([110.0, 100.0]); S.prev_prev_close = np.array([100.0, 110.0])
    S.atr_prev = np.array([2.0, 2.0])
    t = strategies.reversal_short(S, x_atr=1.5, entry="open", exit="next_close")
    assert len(t) == 1 and t[0].next_close and t[0].exit_px == 90.0
    assert t[0].ret == pytest.approx(0.10)


def test_every_grid_is_small():
    assert all(len(g) <= 12 for g in strategies.GRIDS.values())


# ---- net buying (flow spec 2026-12-19) ------------------------------------------------

def _rising_day(n_days=3):
    """Days whose first hour steps up on heavy volume, then flat."""
    days = [dt.date(2025, 3, 3) + dt.timedelta(days=i) for i in range(n_days)]
    C = np.full((n_days, 390), 100.0)
    base = 100.0
    for d in range(n_days):
        C[d, :60] = base + 0.01 + np.arange(60) * 0.01 * (d + 1)   # steady buying from the
        C[d, 60:] = C[d, 59]                                       # prior close, then flat
        base = C[d, -1]
    O = np.hstack([np.full((n_days, 1), 100.0), C[:, :-1]])
    V = np.full((n_days, 390), 1000.0)
    return data.Sessions.from_arrays("X", days, O, np.maximum(O, C), np.minimum(O, C), C, V)


def test_net_buying_enters_after_the_window_and_follows_its_sign():
    S = _rising_day()
    trades = strategies.net_buying(S, window=30, mode="follow", thr=0.1)
    # day 0 has no previous-session sigma -> no signal; days 1-2 are bought at bar 30
    assert [t.day for t in trades] == list(S.days[1:])
    assert all(t.entry_m == 30 and t.side == 1 and t.exit_m == 389 for t in trades)


def test_net_buying_signal_ignores_bars_after_the_window():
    S = _rising_day()
    before = strategies.net_buying(S, window=30, mode="follow", thr=0.1)
    S2 = _rising_day()
    S2.C[-1, 30:] = 50.0                                 # crash after the last day's window
    S2._signed = None
    after = strategies.net_buying(S2, window=30, mode="follow", thr=0.1)
    assert [(t.day, t.side, t.entry_m) for t in before] == [(t.day, t.side, t.entry_m) for t in after]


def test_net_buying_divergence_needs_price_against_flow():
    S = _rising_day()                                    # buying AND price up: no divergence
    assert strategies.net_buying(S, window=30, mode="divergence", thr=0.1) == []
