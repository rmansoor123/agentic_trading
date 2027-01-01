"""The user's rule: identical trades must show identical results on every screen. The same trades go through each part of the platform and are compared with the engine."""
import numpy as np
import pandas as pd
import pytest

from barstore import ledger, plan, practice, practice_plans
from barstore.book import replay
from barstore.lab import engine as E, trade_plans
from barstore.paper.outcome import OutcomeEvaluator
from test_one_rule import engine_trade, rough

DAYS = pd.bdate_range("2024-01-01", periods=70).strftime("%Y-%m-%d").tolist()
SEEDS = range(40)


def frames(seed):
    w = rough(seed); b = pd.DataFrame({k: w[k][:, 0] for k in ("open", "high", "low", "close")}, index=DAYS).rename_axis("date")
    g = np.random.default_rng(1000); c = 400 * np.cumprod(1 + g.normal(0, .01, 70)); o = c * (1 + g.normal(0, .004, 70))
    return w, b.dropna(), pd.DataFrame({"open": o, "high": np.maximum(o, c), "low": np.minimum(o, c), "close": c}, index=DAYS).rename_axis("date")


def market_of(z, spy):
    w = {k: spy[[k]].to_numpy() for k in ("open", "high", "low", "close")}
    return float(E.against_average(pd.DataFrame([z]), w, np.ones((70, 1), bool), 1).iloc[0])


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("side", [1, -1])
def test_morning_plan(seed, side):
    w, b, spy = frames(seed); e = w["open"][1, 0]
    row = {"as_of": DAYS[0], "side": "buy" if side > 0 else "short", "ticker": "A", "name": "", "source": "", "stop": -.06 * side, "target": .09 * side}
    got = plan.trades(pd.DataFrame([row]), {"A": b}, spy, {"buy": 21, "short": 21})[0]; z = engine_trade(w, side, 20, e * (1 - .06 * side), e * (1 + .09 * side))
    assert got["ret"] == pytest.approx(z["gross"]) and got["vs_spy"] == pytest.approx(z["gross"] - side * market_of(z, spy)) and got["exit_date"] == DAYS[z["leave"]]


@pytest.mark.parametrize("seed", SEEDS)
def test_practice_shorts_and_dips(seed):
    w, b, spy = frames(seed)
    got = practice.trades(pd.DataFrame([{"track": "x", "as_of": DAYS[0], "ticker": "A", "name": "", "rank": 1}]), {"A": b}, spy)[0]; z = engine_trade(w, -1, practice.HOLD - 1)
    assert got["ret"] == pytest.approx(z["gross"]) and got["vs_spy"] == pytest.approx(z["gross"] + market_of(z, spy))
    got = practice_plans.trades(pd.DataFrame([{"track": "dips", "as_of": DAYS[0], "buy": "A", "short": None, "buy_name": "", "short_name": ""}]), {"A": b}, spy)[0]; z = engine_trade(w, 1, practice_plans.HOLD - 1)
    assert got["ret"] == pytest.approx(z["gross"]) and got["vs_spy"] == pytest.approx(z["gross"] - market_of(z, spy))


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("side", [1, -1])
def test_ledger(seed, side):
    w, b, _ = frames(seed); e = w["open"][1, 0]; stop, target = e * (1 - .06 * side), e * (1 + .09 * side); s = ledger.on_sessions(b.reset_index(), DAYS)
    got = ledger.simulate_trade(s, DAYS[0], e, stop, target, "long" if side > 0 else "short", 21); z = engine_trade(w, side, 20, stop, target)
    assert got.realized_return == pytest.approx(z["gross"]) and got.bars_held == z["leave"] - z["enter"] + 1
    assert ledger.hold_return(s, DAYS[0], 21) == pytest.approx(engine_trade(w, 1, 20)["gross"])


@pytest.mark.parametrize("seed", SEEDS)
def test_signal_lab_paper_record_and_daily_book(seed):
    w, b, spy = frames(seed); long = b.reset_index().assign(ticker="A")
    f = E.forward_returns(long, (5, 21), DAYS).iloc[0]
    for h in (5, 21):
        assert f[f"fwd_{h}d"] == pytest.approx(engine_trade(w, 1, h - 1)["gross"])
    store = type("S", (), {"benchmark": lambda self, *a, **k: spy.reset_index(), "history": lambda self, *a, **k: b.reset_index()})()
    got = OutcomeEvaluator(store, horizon=21).evaluate(pd.DataFrame([{"as_of": DAYS[0], "ticker": "A", "direction": "BUY"}])).iloc[0]
    assert got["forward_return"] == pytest.approx(engine_trade(w, 1, 20)["gross"])
    r = replay.open_to_open(long, clip=None, sessions=DAYS).set_index("date")["ret"]                    # holding every day from one open to another is one trade
    a, z = 1, next(k for k in range(22, 60) if np.isfinite(w["open"][k, 0]))
    turn = np.full(70, -1); turn[0] = z; s = np.zeros((70, 1), bool); s[0] = True
    assert (1 + r.reindex(DAYS[a - 1: z - 1]).fillna(0)).prod() - 1 == pytest.approx(E.simulate(w, s, 1, out=E.Exit(days=65, rotate=turn), cost=0)["gross"][0])


@pytest.mark.parametrize("side", [1, -1])
def test_trade_plans(side):
    w = rough(3); f = {k: pd.DataFrame(v) for k, v in w.items()}; sig = pd.DataFrame(False, index=range(70), columns=[0]); sig.iloc[20] = True
    if not np.isfinite(w["atr"][20, 0]): w["atr"][20] = f["atr"].iloc[20] = 2.0
    got = trade_plans.simulate(f, sig, f["atr"], side, 2.0, 3.0, False, 10); z = E.simulate(w, sig.to_numpy(), side, out=E.Exit(days=9, stop=2, target=1.5), cost=0)
    assert np.allclose(got["ret"], z["gross"])


def test_backtester_and_account_agree(tmp_path):
    from barstore.backtest.cost import CostModel
    from barstore.backtest.engine import BacktestEngine
    from barstore.backtest.portfolio import EqualWeightTopN
    from barstore.strategy.runner import StrategyRunner
    from test_engine import AlwaysBuy, _bar, _store
    px = [100, 103, 101, 108, 110]; days = DAYS[:5]
    store = _store(tmp_path, [_bar(d, p, p + 1) for d, p in zip(days, px)]); a = np.array(px, float)[:, None]
    got = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=1e7).run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), days[0], days[-1])
    w = {"open": a, "high": a + 1, "low": a, "close": a + 1, "atr": a * 0 + 1}; s = np.zeros((5, 1), bool); s[0] = True
    v = E.portfolio(E.simulate(w, s, 1, out=E.Exit(days=30), cost=0), w, 1, slots=1)["value"]
    assert np.allclose(got.equity_curve["equity"] / 1e7, v, atol=2e-5)


@pytest.mark.parametrize("seed", SEEDS)
def test_logged_ideas_and_strategy_pages(seed):
    from types import SimpleNamespace

    from barstore import ideas
    from barstore.system import measure as Y
    w, b, spy = frames(seed)
    got = ideas.checkpoint_returns(b.reset_index(), DAYS[1], "open", (3, 10), sessions=DAYS)
    for k in (3, 10):
        assert got[k] == pytest.approx(engine_trade(w, 1, k - 1)["gross"])
    one = lambda k: pd.DataFrame(w[k], index=DAYS, columns=["A"]); sig = np.zeros((70, 1), bool); sig[0] = True
    D = SimpleNamespace(o=one("open"), h=one("high"), l=one("low"), c=one("close"), ok=pd.DataFrame(True, DAYS, ["A"]), dv=pd.DataFrame(1e8, DAYS, ["A"]), I=np.array(DAYS), T=70, cols=["A"], lost=np.array([False]), doubted=None, pos={"A": 0}, mend=np.zeros(70, bool), spy_bars={k: spy[[k]].to_numpy() for k in ("open", "high", "low", "close")})
    e = w["open"][1, 0]; stop = np.full((70, 1), e * .94); D.mend[-1] = True
    z = Y.traded(D, SimpleNamespace(n=1, name="x", side=1, sig=sig, hold=20, stop=stop, target=1.5, goal=None, world=None), first="2000").iloc[0]; x = engine_trade(w, 1, 20, e * .94, e * 1.09)
    assert z["gross"] == pytest.approx(x["gross"]) and z["cost"] == pytest.approx(2 * .0012) and z["spy"] == pytest.approx(x["gross"] - .0024 - market_of(x, spy))


@pytest.mark.parametrize("side", [1, -1])
def test_plans_of_the_board_end_like_every_other_trade(side):
    """alpha/plans.py walks millions of past plans at once, so it has its own loop: the same trade must end on the same day at the same price as in the engine."""
    from barstore.alpha import plans as PL
    ends = set()
    for seed in range(40):
        w, b, spy = frames(seed)
        for swing in (.004, .012, .03):
            f = PL.follow(w, np.full(w["close"].shape, swing), np.array([0]), np.array([0]), side, 21)
            p = PL.progress(w, swing, 0, 0, side, 21)
            if f["how"][0] == PL.UNFILLED:
                assert p["status"] == PL.NO_FILL
                continue
            e = w["open"][1, 0]
            a, g = (float(x) for x in PL.distances(swing, 21))
            x = engine_trade(w, side, 20, e * (1 - side * a), e * (1 + side * (min(g, .95) if side < 0 else g)))
            assert f["ret"][0] == pytest.approx(x["gross"]) and p["ret"] == pytest.approx(x["gross"])
            ends.add(int(f["how"][0]))
    assert ends == {PL.STOPPED, PL.REACHED, PL.TIME}                     # every way to end was met


def test_no_other_file_follows_a_trade_on_its_own():
    """A new screen that walks stops and targets by itself would bring back two answers for one trade."""
    import pathlib, re
    root, known = pathlib.Path(__file__).parents[1] / "src/barstore", {"lab/engine.py", "system/measure.py", "intraday_lab/sim.py", "alpha/plans.py"}
    found = {str(p.relative_to(root)) for p in root.rglob("*.py") if re.search(r"(low|lo|against|hit)\b.*<=\s*\(?(stop|line|level)|o\s*<=\s*stop", p.read_text())}
    assert found <= known, found - known
