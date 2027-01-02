"""The frozen momentum accounts, evening by evening: the same as one unbroken run, also when a split or dividend rewrites old prices, and nothing half written."""
import json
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
    far = few[few["account"].str.endswith(S.REBUILT)].assign(account=lambda x: x["account"].str.removesuffix(S.REBUILT))
    both = far.merge(nightly[1], on=["account", "as_of"], suffixes=("", "_whole"))
    assert len(both) == 10 and np.allclose(both["equity"], both["equity_whole"], rtol=1e-9) and np.allclose(both["dial"], both["dial_whole"])        # also the one that follows the baseline's daily returns
    assert S.faults(tmp_path / "c") == []


def test_nothing_is_decided_for_a_missed_evening(nightly, past, tmp_path):
    """Phase 9.1: the real record holds only orders written down before their open; what the rules would have wanted is a record of its own."""
    M, pair, seed = past
    home, d = tmp_path / "m", [str(x) for x in M.days]
    go(home, past, range(T1, T1 + 4))
    assert S.summary(home)["baseline"]["missed"] == [] and S.summary(home)["baseline"]["rebuilt"] is None and not C.read(home, "money")["account"].str.endswith(S.REBUILT).any()
    go(home, past, [T1 + 9])                                                                 # five sessions without an evening
    t = C.read(home, "trades")
    real, far = t[~t["account"].str.endswith(S.REBUILT)], t[t["account"].str.endswith(S.REBUILT)]
    late = real[real["as_of"] == d[T1 + 9]]
    assert len(late) and set(late["decided_on"]) == {d[T1 + 3]} and set(late["decided_at"]) == {"now"}        # only what the last evening had asked for
    full = far[far["session"] > d[T1 + 4]]
    assert len(full) and full["decided_at"].isna().all()                                       # worked out afterwards: no time at which it was written down
    assert real.groupby(["account", "session"]).size().get(("baseline", d[T1 + 7]), 0) == 0
    go(home, past, range(T1 + 10, T1 + 14))
    z = S.summary(home)["baseline"]
    assert z["missed"] == d[T1 + 4: T1 + 9] and z["evenings"] == 9 and z["rebuilt"]["since"] == d[T1 + 9]
    whole = nightly[1]
    assert z["rebuilt"]["equity"] == pytest.approx(whole[(whole["account"] == "baseline") & (whole["as_of"] == d[T1 + 13])]["equity"].iloc[0], abs=.01) and z["equity"] != z["rebuilt"]["equity"]
    t = C.read(home, "trades")
    t = t[~t["account"].str.endswith(S.REBUILT) & (t["as_of"] > d[T1])]
    assert (t["decided_on"] < t["session"]).all() and not t["decided_on"].isin(z["missed"]).any() and S.faults(home) == []


def test_a_job_after_the_open_decides_nothing(past, tmp_path):
    M, pair, seed = past
    home, d = tmp_path / "l", [str(x) for x in M.days]
    go(home, past, range(T1, T1 + 3))
    run = lambda t, late, stamp="now": S.night(home, until(M, t), pair[t - 59: t + 1], seed, d[t], stamp, late)
    assert run(T1 + 3, True, "after the open")
    w = C.read(home, "state")
    w = w[w["account"].eq("baseline") & w["part"].eq(-2)]
    a, b = (set(w[w["as_of"] == d[k]]["ticker"]) for k in (T1 + 2, T1 + 3))
    assert a == b                                                                             # the orders of the evening before stand, no new ones
    assert run(T1 + 4, False) and not run(T1 + 4, False, "again")
    assert S.summary(home)["baseline"]["missed"] == [d[T1 + 3]] and S.faults(home) == []


def test_a_run_that_broke_off_is_repeated_whole(past, tmp_path):
    home, other, (M, _, _) = tmp_path / "r", tmp_path / "o", past
    go(home, past, [T1, T1 + 1, T1 + 4])
    for n in S.TABLES:                                                                       # files of the next evening without their line in the log
        (home / n / f"{M.days[T1 + 5]}.parquet").write_bytes(b"half")
    go(home, past, [T1 + 5])
    go(other, past, [T1, T1 + 1, T1 + 4, T1 + 5])
    pd.testing.assert_frame_equal(C.read(home, "money"), C.read(other, "money"))
    assert S.faults(home) == [] and (home / "orphans").exists()


def test_the_size_follows_the_baselines_swings(nightly, past):
    M, _, seed = past
    m = nightly[1]
    b = m[m["account"] == "baseline"]
    r = [*seed["returns"], *[x for z in b["returns"] for x in json.loads(z)]]
    assert [len(json.loads(z)) for z in b["returns"]] == [1] * (T - T1) and json.loads(b["returns"].iloc[0])[0] != 0        # the session of the first evening too
    assert np.allclose(b["equity"].iloc[1:] / b["equity"].to_numpy()[:-1] - 1, [json.loads(z)[0] for z in b["returns"].iloc[1:]])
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


def wrong_until(M, t, j, x, step):
    """The evening's prices while the file does not know that a step of stock j at session x was a split or dividend."""
    N, a = until(M, t), max(t + 1 - 60, 0)
    for k in (N.open, N.close, N.raw):
        k[x - a:, j] *= step
    return N


def held(home, M, t, name="baseline"):
    s = C.read(home, "state")
    return s[(s["account"] == name) & (s["as_of"] == M.days[t]) & (s["part"] == -1)].set_index("ticker")["value"]


@pytest.mark.parametrize("step", [2 / 3, .98, 3.0])
def test_a_split_learned_late_is_corrected_and_the_first_record_stays(past, nightly, tmp_path, step):
    M, pair, seed = past
    home, x = tmp_path / "s", T1 + 8
    go(home, past, range(T1, x))
    j = list(M.names).index(held(home, M, x - 1).drop("SPY", errors="ignore").idxmax())
    M.raw[x:, j] *= step                                                                     # the ticket price really moved; the adjusted ones know why only a day later
    try:
        bad = wrong_until(replace(M, raw=np.where(np.arange(T)[:, None] >= x, 1.0, 1.0) * M.raw), x, j, x, 1.0)
        bad.close[-1, j] *= step
        bad.open[-1, j] *= step
        S.night(home, bad, pair[x + 1 - 60: x + 1], seed, str(M.days[x]), "now", False)
        first = C.read(home, "money")
        go(home, past, range(x + 1, T))
    finally:
        M.raw[x:, j] /= step
    m = C.read(home, "money")
    pd.testing.assert_frame_equal(first, m[m["as_of"] <= M.days[x]])
    z = m[m["as_of"] == M.days[x + 1]].set_index("account")
    a, b = (q[q["as_of"] == M.days[x + 1]].set_index("account")["equity"] for q in (m, nightly[1]))
    wrong = first[first["as_of"] == M.days[x]].set_index("account")["equity"] - nightly[1][nightly[1]["as_of"] == M.days[x]].set_index("account")["equity"]
    assert abs(wrong["baseline"]) > 20 and z["corrected"]["baseline"] == pytest.approx(-wrong["baseline"], rel=.02)
    assert abs(a["baseline"] - b["baseline"]) < 25                                              # only the size of that evening's orders differs
    assert S.faults(home) == []


def test_a_held_stock_that_stops_trading_is_kept_and_paid_when_proven(past, tmp_path):
    M, pair, seed = past
    x = T1 + 5
    go(tmp_path / "h", past, range(T1, x))
    j = list(M.names).index(held(tmp_path / "h", M, x - 1).drop("SPY", errors="ignore").idxmax())
    Q = replace(M, open=M.open.copy(), close=M.close.copy())
    Q.open[x:, j], Q.close[x:, j] = np.nan, M.close[x - 1, j]
    for proof in (None, x + 20):
        home = tmp_path / str(proof)
        go(home, past, range(T1, x))
        for t in range(x, T):
            N = until(Q, t)
            if proof and t >= proof:
                N.settle[j] = 2                                                          # an ending that lies before the last evening
            S.night(home, N, pair[t - 59: t + 1], seed, str(M.days[t]), "now", False)
        keep = [held(home, M, t).get(M.names[j], 0.0) for t in range(x, T)]
        assert np.allclose(keep[: 20], keep[0]) and keep[0] > 0
        assert (keep[-1] == 0) == bool(proof) and S.faults(home) == []
        if proof:
            p = C.read(home, "trades")
            p = p[(p["what"] == "paid out") & (p["account"] == "baseline")]
            assert p["worth"].tolist() == pytest.approx([-keep[0]]) and p["session"].tolist() == [M.days[proof]]


def test_a_held_stock_gone_from_the_price_file_stands_still(past, tmp_path):
    M, pair, seed = past
    home, x = tmp_path / "g", T1 + 5
    go(home, past, range(T1, x))
    h = held(home, M, x - 1)
    young = h.drop([*held(home, M, x - 2).index, "SPY"], errors="ignore")                         # its own part does not sell it soon
    j = list(M.names).index(young.idxmax())
    on = np.arange(len(M.names)) != j
    less = lambda N: replace(N, names=N.names[on], **{k: getattr(N, k)[..., on] for k in ("open", "close", "raw", "dollars", "swing", "short", "settle")}, **{k: getattr(N, k)[..., on[:-1]] for k in ("score", "beta", "sector")})
    for t in range(x, x + 4):
        S.night(home, less(until(M, t)), np.full((60, len(M.names) - 2, 2), -1), seed, str(M.days[t]), "now", False)
        assert held(home, M, t)[M.names[j]] == pytest.approx(h[M.names[j]])
    go(home, past, [x + 4])                                                              # and it goes on when the file knows it again
    y = C.read(home, "trades")
    y = y[(y["account"] == "baseline") & (y["ticker"] == M.names[j]) & (y["session"] == M.days[x + 4])]["worth"].sum()       # the limits may cut it on that day
    assert held(home, M, x + 4)[M.names[j]] == pytest.approx((h[M.names[j]] / M.close[x - 1, j] + y / M.open[x + 4, j]) * M.close[x + 4, j], rel=1e-6) and S.faults(home) == []
