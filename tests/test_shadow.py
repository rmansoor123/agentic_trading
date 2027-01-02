"""The frozen momentum accounts, evening by evening: the same as one unbroken run, also when a split or dividend rewrites old prices, and nothing half written."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from barstore.book import account as A
from barstore.trade import commit as C, shadow as S
from test_book_account import market

T0, T1, T = 90, 91, 130                                  # the seed, the first evening, the last one


@pytest.fixture(scope="module")
def past():
    M = market(T=T, N=120, seed=8)
    M.short[:] = .01
    r = np.random.default_rng(2)
    pair = np.where(r.random((T, 120, 2)) < .5, r.integers(0, 120, (T, 120, 2)), -1).astype("int32")
    pair[pair == np.arange(120)[None, :, None]] = -1
    dial = np.ones(T)
    base = A.run(M, S.BASE, last=T0)
    dial[:T0 + 1] = 1.0
    state, money = [], []
    for name, (_, v) in S.RULES.items():
        st = {}
        N = replace(M, pair=pair) if name == "matched short" else replace(M, dial=dial) if name == "volatility-adjusted" else M
        d = A.run(N, v, last=T0, state=st)
        s, m = S.freeze(name, st, until(M, T0), float(d["equity"].iloc[-1]))
        state.append(s)
        money.append(m | {"ret": 0.0, "borrowed": 0.0, "fees": 0.0, "paid_out": 0.0})
    as_of = str(M.days[T0])
    returns = (base["equity"].pct_change().dropna().tolist() * 3)[-S.WINDOW:]
    return M, pair, {"as_of": as_of, "state": pd.concat(state).assign(as_of=as_of), "money": pd.DataFrame(money).assign(as_of=as_of), "returns": returns}


def until(M, t, scale=1.0, back=60):
    a = max(t + 1 - back, 0)
    cut = lambda x: x[a: t + 1]
    return replace(M, days=cut(M.days), open=cut(M.open) * scale, close=cut(M.close) * scale, raw=cut(M.raw), dollars=cut(M.dollars), swing=cut(M.swing), short=cut(M.short), score=cut(M.score), beta=cut(M.beta), settle=np.full(len(M.names), t + 1 - a))


def go(home, past, evenings, scale=lambda t: 1.0):
    M, pair, seed = past
    for t in evenings:
        a = max(t + 1 - 60, 0)
        S.night(home, until(M, t, scale(t)), pair[a: t + 1], seed, str(M.days[t]), "now", False)
    return C.read(home, "money")


@pytest.fixture(scope="module")
def nightly(past, tmp_path_factory):
    home = tmp_path_factory.mktemp("a")
    return home, go(home, past, range(T1, T))


def test_it_starts_with_cash_and_asks_for_what_the_rules_hold(nightly, past):
    home, m = nightly
    a, s = m[m["as_of"] == past[0].days[T1]], C.read(home, "state")
    assert (a["equity"] == S.EQUITY).all() and (a["cash"] == S.EQUITY).all() and set(a["account"]) == set(S.RULES)
    first = s[s["as_of"] == past[0].days[T1]]
    assert not (first["part"] == -1).any()
    want = first[first["part"] == -2].groupby("account")["value"].sum()
    assert want["baseline"] > 150_000 and want["index hedge"] < want["baseline"] * .8
    assert S.faults(home) == []


@pytest.mark.parametrize("name", ["baseline", "risk-constrained", "index hedge", "matched short"])
def test_evening_by_evening_is_the_unbroken_account(nightly, past, name):
    M, pair, seed = past
    st = S.thaw(seed["state"][seed["state"]["account"] == name], seed["money"][seed["money"]["account"] == name].iloc[0].to_dict(), M, T0)
    N, v = replace(M, pair=pair) if name == "matched short" else M, S.RULES[name][1]
    d = A.run(N, v, first=T1, last=T1, state=st)
    st = S.begin(st, M, float(d["equity"].iloc[-1]))
    d = A.run(N, v, first=T1 + 1, last=T - 1, state=st)
    mine = nightly[1][nightly[1]["account"] == name]["equity"].to_numpy()[1:]
    assert np.allclose(mine, d["equity"].to_numpy(), rtol=1e-9)


def test_rewritten_prices_and_missed_evenings_change_nothing(nightly, past, tmp_path):
    """All adjusted prices are scaled anew every evening, as dividends do."""
    m = go(tmp_path / "b", past, range(T1, T), lambda t: .9 + .002 * (t % 50))
    assert np.allclose(m["equity"], nightly[1]["equity"], rtol=1e-9)
    few = go(tmp_path / "c", past, [T1, T1 + 1, T1 + 6, T - 1])
    at = nightly[1]["as_of"].isin(few["as_of"]) & nightly[1]["account"].ne("volatility-adjusted")
    assert np.allclose(few[few["account"].ne("volatility-adjusted")]["equity"], nightly[1][at]["equity"], rtol=1e-9)
    assert S.faults(tmp_path / "c") == []


def test_the_size_follows_the_baselines_swings(nightly, past):
    M, _, seed = past
    m = nightly[1]
    r = [*seed["returns"], *m[m["account"] == "baseline"]["ret"].tolist()[1:]]
    want = S.size(np.array(r))
    got = m[m["account"] == "volatility-adjusted"]["dial"].iloc[-1]
    assert abs(got - want) < A.STEP or got == 1.0
    assert S.size(np.full(126, .0)) == 1.0 and S.size(np.tile([.03, -.03], 63)) == pytest.approx(.15 / (.03 * 252 ** .5), rel=.01) and S.size(np.ones(5)) == 1.0


def test_an_evening_once_and_a_forged_one_is_refused(nightly, past, tmp_path):
    M, pair, seed = past
    home = tmp_path / "d"
    go(home, past, [T1, T1 + 1])
    before = C.read(home, "money")
    assert not S.night(home, until(M, T1 + 1), pair[T1 + 2 - 60: T1 + 2], seed, str(M.days[T1 + 1]), "later", False)
    pd.testing.assert_frame_equal(before, C.read(home, "money"))
    f = home / "money" / f"{M.days[T1]}.parquet"
    pd.read_parquet(f).assign(cash=1e6).to_parquet(f, index=False)
    with pytest.raises(C.Broken):
        S.night(home, until(M, T1 + 2), pair[T1 + 3 - 60: T1 + 3], seed, str(M.days[T1 + 2]), "now", False)


def test_a_late_start_is_no_start(past, tmp_path):
    M, pair, seed = past
    assert not S.night(tmp_path / "e", until(M, T1), pair[T1 + 1 - 60: T1 + 1], seed, str(M.days[T1]), "now", True)
    assert S.summary(tmp_path / "e") == {}


def test_a_held_stock_without_prices_stops_it_in_words(past, tmp_path):
    M, pair, seed = past
    s = seed["state"].copy()
    s.iloc[0, s.columns.get_loc("ticker")] = "GONE"
    with pytest.raises(ValueError, match="no prices for GONE"):
        S.night(tmp_path / "f", until(M, T1), pair[T1 + 1 - 60: T1 + 1], {**seed, "state": s}, str(M.days[T1]), "now", False)
