"""Phase 7.1: no gain or loss from a price nobody can trust, and a paper account that forgets nothing and rewrites nothing."""
import numpy as np
import pandas as pd
import pytest

from barstore.trade import follow as F, ledger as L, portfolio as A, rules as R, study as Z
from barstore.trade.world import World, plain

N0 = 200_000.0


def days(n):
    return [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=n)]


def world(paths, upto=None, doubt=(), sd=.02, lost=()):
    """paths: {ticker: closes, NaN for no trade}; opens at the close before. doubt: (ticker, session) of a doubtful step into that session."""
    names, c = list(paths), np.array(list(paths.values()), float).T
    c = c[:upto] if upto else c
    was = pd.DataFrame(c).ffill().shift(1).bfill().to_numpy()
    o = np.where(np.isfinite(c), was, np.nan)
    d = np.zeros((len(c) + 1, len(names)), int)
    for t, s in doubt:
        d[s + 1:, names.index(t)] += 1
    w = plain({"open": o, "close": c, "high": np.fmax(o, c), "low": np.fmin(o, c)}, np.full(c.shape, sd), np.array([n in lost for n in names]), d)
    return World(np.array(days(len(c))), names, w.a)


def frame(W, t, j, side, h, p):
    """Trades for the account, as the studies make them."""
    q = pd.DataFrame({"t": t, "j": j, "dollars": 1e12, "vol_21": .02, "si": 0.0})
    z = Z.table(W, q, h, side, p)
    return z.assign(j=q["j"], side=side, away=.05, sd=.02, vol_21=.02, dollars=1e12, sector=np.arange(len(q)), order=1.0, fee=0.0, rate=0.0)[z["entry"] == F.OPENED]


JUMP = [100.0] * 5 + [130.0] * 15                                            # a step of 30% that no source confirms


@pytest.mark.parametrize("side", [1, -1])
def test_a_doubtful_price_is_never_a_gain_or_a_loss(side):
    W = world({"AAA": JUMP}, doubt=[("AAA", 5)])
    x, y = F.trade(W, [1], [0], side, 10, R.HELD)
    assert y["how"][0] == F.DOUBT and y["out"][0] == -1 and np.isnan(y["px_out"][0]) and np.isnan(y["ret"][0]) and y["stale"][0] == 5
    d = A.run(W, frame(W, [1], [0], side, 10, R.HELD), first=0)
    assert d["equity"].tolist() == pytest.approx([N0] * len(d))                # before: $201,200 for the buy
    assert d["held"].iloc[-1] == 1 and abs(d["long"].iloc[-1] + d["short"].iloc[-1]) == pytest.approx(.02, abs=1e-6) and d["unresolved"].iloc[-1] == pytest.approx(.02, abs=1e-6)
    assert d["unresolved"].iloc[4] == 0                                        # nobody knew before


def test_what_was_sold_before_the_doubt_stays_sold():
    up = [100.0] * 3 + [106.0] * 4 + [150.0] * 10
    W = world({"AAA": up}, doubt=[("AAA", 7)])
    p = R.Plan("now", "none", "half")
    y = F.trade(W, [1], [0], 1, 10, p)[1]
    assert y["half_at"][0] == 3 and y["how"][0] == F.DOUBT
    d = A.run(W, frame(W, [1], [0], 1, 10, p), first=0)
    assert d["equity"].iloc[-1] == d["equity"].iloc[6] > N0
    W = world({"AAA": [100.0] * 5 + [130.0] * 12}, doubt=[("AAA", 5)])
    assert F.trade(W, [1], [0], 1, 10, p)[1]["half_at"][0] == -1                # a part sold at the doubtful price was not sold


def test_a_trade_over_before_the_doubt_keeps_its_result():
    W = world({"AAA": JUMP}, doubt=[("AAA", 5)])
    y = F.trade(W, [0], [0], 1, 4, R.HELD)[1]
    assert y["how"][0] == F.TIME and y["out"][0] == 4


def test_the_account_refuses_an_exit_without_a_result():
    W = world({"AAA": JUMP})
    x = frame(W, [1], [0], 1, 10, R.HELD).assign(how=F.DOUBT)
    with pytest.raises(ValueError):
        A.run(W, x, first=0)


# ---- the account book
def leads(W, rows, **k):
    """rows: (ticker, side, h, session first seen[, order])."""
    return pd.DataFrame([{"id": f"{a}-{b}-leader-{h}-{W.days[t]}", "ticker": a, "side": b, "kind": "leader", "h": h, "first": str(W.days[t]), "main": R.USUAL.id, "class": "paper", "order": (o or [.4])[0], "sector": a, "dollars": 1e12, "vol_21": .02, "si": .01, "sd": .02, "close": float(W["last"][t, W.pos[a]])} | k for a, b, h, t, *o in rows])


def go(home, W, seen, late=False, raw=None, **k):
    return L.night(home, W, seen, str(W.days[-1]), f"{W.days[-1]}T23:00:00+00:00", late, np.ones((W.T, W.N)) if raw is None else raw, **k)


def whole(home):
    """The books balance on every session, whatever happened."""
    e, q = L.entries(home), L.equity(home)
    assert (q["cash"] + q["long"] + q["short"] - q["equity"]).abs().max() < .02
    for a, g in q.groupby("account"):
        assert (g["equity"] - (N0 + g["realized"] + g["unrealized"] - g["fees"] - g["borrowed"] + g["corrected"])).abs().max() < .02
        assert g["session"].is_unique and g["session"].is_monotonic_increasing
        x = e[e["account"] == a]
        for s, c in zip(g["session"], g["cash"]):
            assert x.loc[x["booked"] <= s, "cash"].sum() == pytest.approx(c, abs=.02)
    assert L.unbroken(home)


def test_a_result_stays_when_its_opportunity_is_long_gone(tmp_path):
    """Before: the account was worked out from opportunities of the last h + 40 sessions, and went back to $200,000."""
    rise = [100.0] * 7 + [200.0] * 113
    paths = {"AAA": rise, "BBB": [50.0] * 120}
    now = leads(world(paths, 6), [("AAA", "buy", 10, 5)])
    for n in range(6, 121):
        go(tmp_path, world(paths, n), now)
    q = L.equity(tmp_path)
    q = q[q["account"] == "buy"].set_index("session")["equity"]
    assert len(q) == 115 and q.iloc[-1] == q.iloc[20] > N0 + 300
    whole(tmp_path)


def test_decisions_are_written_before_the_open_and_never_changed(tmp_path):
    paths = {"AAA": [100.0] * 6 + [90.0] * 3}
    now = leads(world(paths, 4), [("AAA", "buy", 5, 3)])
    go(tmp_path, world(paths, 4), now)
    e = L.entries(tmp_path)
    d = e[(e["what"] == "decided") & (e["account"] == "buy")]
    assert len(d) == 1 and d["shares"].item() == 40 and d["known_on"].item() == days(4)[3]
    f = tmp_path / f"entries/{days(4)[3]}.parquet"
    was = f.read_bytes()
    go(tmp_path, world({"AAA": [50.0] * 9}, 4), now)                            # a second run of the evening, with other prices
    for n in range(5, 10):
        go(tmp_path, world(paths, n), now)
    assert f.read_bytes() == was
    e = L.entries(tmp_path)
    x = e[(e["account"] == "buy") & e["id"].notna()]
    assert x["what"].tolist() == ["decided", "filled", "sold"] and x["known_on"].tolist() == [days(9)[3], days(9)[4], days(9)[6]]
    whole(tmp_path)


def test_a_late_evening_decides_nothing(tmp_path):
    paths = {"AAA": [100.0] * 12}
    now = leads(world(paths, 4), [("AAA", "buy", 5, 3)])
    go(tmp_path, world(paths, 4), now, late=True)
    go(tmp_path, world(paths, 5), now)
    assert not L.entries(tmp_path)["what"].isin(["decided", "filled"]).any()


def test_missed_evenings_are_made_up_in_order(tmp_path):
    r = np.random.default_rng(0)
    paths = {f"T{i}": (100 * np.exp(np.cumsum(r.normal(0, .02, 30)))).tolist() for i in range(6)}
    now = leads(world(paths, 4), [(f"T{i}", "buy", 10, 3) for i in range(6)])
    for n in range(4, 31):
        go(tmp_path / "a", world(paths, n), now)
    for n in (4, 9, 10, 25, 30):
        go(tmp_path / "b", world(paths, n), now)
    a, b = (L.equity(tmp_path / k).sort_values(["account", "session"]) for k in "ab")
    assert a["equity"].tolist() == pytest.approx(b["equity"].tolist()) and b["late"].sum() > a["late"].sum() == 0
    whole(tmp_path / "b")


def test_a_later_price_file_adds_a_correction_and_changes_nothing(tmp_path):
    good, now = {"AAA": [100.0] * 6 + [106.0] * 12}, None
    other = {"AAA": [100.0] * 6 + [104.0] * 12}
    now = leads(world(good, 4), [("AAA", "buy", 5, 3)])
    for n in range(4, 12):
        go(tmp_path, world(good, n), now)
    e = L.entries(tmp_path)
    sold = e[(e["what"] == "sold") & (e["account"] == "buy")]
    go(tmp_path, world(other, 12), now)
    go(tmp_path, world(other, 13), now)
    e2 = L.entries(tmp_path)
    assert e2.iloc[:len(e)].equals(e) or e2[e2["known_on"] <= days(12)[10]].reset_index(drop=True).equals(e)
    c = e2[(e2["what"] == "corrected") & (e2["account"] == "buy")]
    assert len(c) == 1 and c["cash"].item() == pytest.approx(-2 * 40, abs=.1) and c["id"].item() == sold["id"].item() and c["note"].item()
    whole(tmp_path)


@pytest.mark.parametrize("to, back", [(106.0, True), (95.0, False)])
def test_a_result_that_becomes_doubtful_gives_back_a_gain_and_keeps_a_loss(tmp_path, to, back):
    paths = {"AAA": [100.0] * 6 + [to] * 12}
    now = leads(world(paths, 4), [("AAA", "buy", 5, 3)])
    for n in range(4, 12):
        go(tmp_path, world(paths, n), now)
    had = L.equity(tmp_path).query("account == 'buy'")["realized"].iloc[-1]
    for n in (12, 13):
        go(tmp_path, world(paths, n, doubt=[("AAA", 6)]), now)
    e, q = L.entries(tmp_path), L.equity(tmp_path)
    c = e[(e["what"] == "corrected") & (e["account"] == "buy")]
    assert len(c) == 1 and "doubt" in c["note"].item()
    q = q[q["account"] == "buy"]
    assert (q["realized"] + q["corrected"]).iloc[-1] == pytest.approx(0 if back else had, abs=.05) and (had > 0) == back
    whole(tmp_path)


def test_a_split_changes_neither_shares_nor_value(tmp_path):
    flat = {"AAA": [100.0] * 20}
    now = leads(world(flat, 4), [("AAA", "buy", 10, 3)])
    for n in range(4, 9):
        go(tmp_path, world(flat, n), now)
    half = {"AAA": [50.0] * 20}                                                 # two for one on session 9: the whole past is told again at half the price
    raw = np.ones((20, 1)) * 2
    raw[9:] = 1
    for n in range(10, 20):
        go(tmp_path, world(half, n), now, raw=raw[:n])
    q, e = L.equity(tmp_path), L.entries(tmp_path)
    q = q[q["account"] == "buy"]
    fee = e["fee"].sum()
    assert (q["equity"] >= N0 - fee - .01).all() and not e["what"].eq("corrected").any()
    whole(tmp_path)


def test_limits_hold_at_the_decision_and_at_the_fill(tmp_path):
    paths = {f"T{i:02d}": [100.0] * 4 + [101.0] * 6 for i in range(70)}
    now = leads(world(paths, 4), [(k, "buy", 5, 3, 1 - i / 100) for i, k in enumerate(paths)] + [(k, "short", 5, 3, 1 - i / 100) for i, k in enumerate(paths)])
    now["sector"] = [f"S{i % 2}" for i in range(len(now))]
    for n in range(4, 8):
        go(tmp_path, world(paths, n), now)
    e, q = L.entries(tmp_path), L.equity(tmp_path)
    g = q[q["account"] == "buy"]
    assert g["held"].max() == 26 and e[(e["account"] == "buy") & (e["what"] == "passed over")]["note"].str.contains("sector").all()     # two sectors of 25%: twelve names of 2% each and one of half the size
    assert (q["cash"] + q["long"] + q["short"] - q["equity"]).abs().max() < .02


def test_the_book_and_the_study_account_agree(tmp_path):
    """Same trades, same limits: whole shares and the size decided the evening before are all that differs."""
    r = np.random.default_rng(3)
    T, n = 70, 25
    c = 100 * np.exp(np.cumsum(r.normal(0, .015, (T, n)), 0))
    paths = {f"T{i:02d}": c[:, i].tolist() for i in range(n)}
    W = world(paths)
    what = [(f"T{i:02d}", "buy", 10, t) for i in range(n) for t in range(5 + i % 3, 50, 11)]
    seen = leads(W, what)
    for m in range(4, T + 1):
        go(tmp_path, world(paths, m), seen[seen["first"] <= str(W.days[m - 1])], start=1e9)
    q = L.equity(tmp_path)
    mine = q[q["account"] == "buy"].set_index("session")["equity"]
    t, j = np.array([W.day[x] for x in seen["first"]]), np.array([W.pos[x] for x in seen["ticker"]])
    x = frame(W, t, j, 1, 10, R.USUAL)
    from barstore.lab import execution as X
    x = x.assign(fee=X.one_way(np.full(len(x), 1e12), np.full(len(x), .02)))
    study = A.run(W, x, equity=1e9, first=3)["equity"]
    assert abs(mine.iloc[-1] / 1e9 - 1) > .002 and (mine / study.reindex(mine.index) - 1).abs().max() < 2e-4


def test_over_a_hundred_sessions_with_everything_that_goes_wrong(tmp_path):
    """Overlapping trades on both sides, halts, a stock that vanishes with and without proof, a doubtful step, a corrected price file and missed evenings. The books balance on every session and nothing written is ever changed."""
    r = np.random.default_rng(7)
    T, n = 130, 30
    c = 100 * np.exp(np.cumsum(r.normal(0, .02, (T, n)), 0))
    c[40:47, 0], c[60:, 1], c[60:, 2] = np.nan, np.nan, np.nan
    c[50:, 3] *= 1.6
    paths = {f"T{i:02d}": c[:, i] for i in range(n)}
    fixed = {k: np.where((np.arange(T) == 69) & (k == "T05"), v * 1.01, v) for k, v in paths.items()}
    full = world(paths)
    what = [(f"T{i:02d}", "buy" if (i + t) % 3 else "short", h, t, float(r.random())) for t in range(5, 115, 4) for i, h in zip(4 + r.choice(n - 4, 6, replace=False), r.choice([5, 10, 21], 6)) if np.isfinite(c[t, i])]
    what += [(f"T{i:02d}", "buy", 21, 38 if i == 0 else 48 if i == 3 else 55, .99) for i in (0, 1, 2, 3)]
    seen, kept = leads(full, what).drop_duplicates("id"), {}
    for m in range(5, T + 1):
        if m in (33, 34, 80):
            continue
        W = world(fixed if m > 75 else paths, m, doubt=[("T03", 50)] if m > 50 else [], lost=["T02"])
        go(tmp_path, W, seen[seen["first"] <= str(W.days[-1])])
        kept |= {f: f.read_bytes() for f in tmp_path.rglob(f"{W.days[-1]}.parquet")}
    assert len(kept) == 4 * (T - 7) and all(f.read_bytes() == b for f, b in kept.items())
    whole(tmp_path)
    q, e, h = L.equity(tmp_path), L.entries(tmp_path), L.holdings(tmp_path)
    assert q.groupby("account")["session"].nunique().eq(T - 4).all()
    b = e[e["account"] == "buy all"]
    assert b["what"].eq("filled").sum() > 60
    last = h[(h["known_on"] == h["known_on"].max()) & (h["account"] == "buy all")].set_index("ticker")
    for t in ("T02", "T03"):                                                   # gone without proof; a doubtful step: still held, no result, money tied
        assert last.at[t, "kind"] == "unresolved" and last.at[t, "value"] > 0
    assert last.at["T03", "price"] == pytest.approx(c[49, 3], rel=1e-5)
    assert "T01" not in last.index and b[(b["ticker"] == "T01") & (b["what"] == "sold")]["note"].str.contains("left the exchange").any()
    done = b[b["what"].isin(["sold"])]["id"]
    assert done.is_unique and set(done) <= set(b.loc[b["what"] == "filled", "id"])


def test_tampering_with_the_book_is_seen(tmp_path):
    paths = {"AAA": [100.0] * 12}
    now = leads(world(paths, 4), [("AAA", "buy", 5, 3)])
    for n in range(4, 8):
        go(tmp_path, world(paths, n), now)
    assert L.unbroken(tmp_path)
    f = sorted((tmp_path / "entries").glob("*.parquet"))[0]
    x = pd.read_parquet(f)
    x.loc[x["what"] == "decided", "shares"] += 1
    x.to_parquet(f, index=False)
    assert not L.unbroken(tmp_path)


def test_a_stock_gone_from_the_price_file_does_not_stop_the_book(tmp_path):
    """Found in review: a held stock without a column raised every evening, and all accounts stood still for good."""
    P = {"AAA": [100.] * 12, "BBB": [50.] * 5 + [51.] * 7}
    s = leads(world(P), [("AAA", "buy", 10, 3), ("BBB", "buy", 10, 3)])
    for n in (4, 5, 6):
        go(tmp_path, world(P, n), s)
    mine = lambda: (lambda h: h[(h["account"] == h["account"].iloc[-1]) & (h["known_on"] == h["known_on"].iloc[-1])].set_index("ticker"))(L.holdings(tmp_path))
    was = mine()["value"]
    assert set(was.index) == {"AAA", "BBB"}
    Q = {"AAA": P["AAA"], "NEW": P["BBB"]}
    for n in (7, 8):
        go(tmp_path, world(Q, n), s)
        h = mine()
        assert h["value"].to_dict() == pytest.approx(was.to_dict()) and h["kind"].to_dict() == {"AAA": "open", "BBB": "unresolved"}
    go(tmp_path, world(P, 9), s)
    assert set(mine()["kind"]) == {"open"} and L.faults(tmp_path) == []
