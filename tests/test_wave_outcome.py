"""Phase 8.1: a wave is right, wrong, or has no label; a path that cannot be seen never becomes a wave that failed."""
import numpy as np
import pytest

from barstore.regime import outcome as O
from barstore.trade import follow as F, rules as R
from test_account_truth import world

NAN, H, SD = np.nan, 10, .02                            # one unit: 6.32%
FLAT = [100.0] * 3


def one(path, **k):
    path = [*path, *[path[-1]] * max(0, 40 - len(path))] if k.pop("fill", True) else path
    W = world({"AAA": path}, **k)
    return {a: b[0] for a, b in O.follow(W, np.array([2]), np.array([0]), H, np.array([SD])).items()}


@pytest.mark.parametrize("path, how", [([*FLAT, 100, 103, 107], O.TARGET), ([*FLAT, 100, 97, 95], O.STOP), ([*FLAT, 101, 102, 101], O.EXPIRED)])
def test_what_was_seen_is_right_or_wrong(path, how):
    y = one(path)
    assert y["how"] == how and O.right(np.array([how]))[0] == (how == O.TARGET) and y["whole"]


def test_the_audits_case_a_stock_that_never_trades_after_its_entry():
    """Before: 'wrong'. There is an entry, and then no price at all."""
    path = [*FLAT, 100, *[NAN] * 36]
    y = one(path, lost=["AAA"])
    assert y["how"] == O.UNRESOLVED and np.isnan(O.right(np.array([y["how"]]))[0]) and not y["whole"]
    assert one(path)["how"] == O.LEFT                                            # proven to have left: its last price is its end
    assert one([*FLAT, 100, *[NAN] * 12], fill=False)["how"] == O.LEFT
    from run_phase8_ideas import touch
    was = touch(world({"AAA": path}, lost=["AAA"]), np.array([2]), np.array([0]), H, np.array([SD], "float32"))
    assert was[5][0] and was[0][0] == 0                                          # the old judge: complete, and no target


def test_halts_gaps_and_doubt():
    assert one([*FLAT, 100, 100, *[NAN] * 9], fill=False)["how"] == O.HALTED      # not long enough silent to say
    assert one([*FLAT, 100, NAN, NAN, 101, 108])["how"] == O.TARGET               # trading came back within its time
    assert one([*FLAT, 100, NAN, NAN, NAN, 101, 101])["how"] == O.MISSING         # three of ten sessions unseen, neither came
    assert one([*FLAT, 100, 107, *[NAN] * 30], lost=["AAA"])["how"] == O.TARGET   # touched before prices ended
    assert one([*FLAT, 100, 100, 160], doubt=[("AAA", 5)])["how"] == O.DOUBTFUL
    y = one([*FLAT, 100, 107, 107, 160], doubt=[("AAA", 6)])
    assert y["how"] == O.TARGET and not y["whole"] and y["best"] == pytest.approx(.07 / .0632, rel=.01)


def test_not_entered_and_not_over():
    assert one([*FLAT, NAN, 107, 107])["how"] == O.NOT_ENTERED
    W = world({"AAA": [100.0] * 40})
    W.a["open"][3, 0] = W.a["high"][3, 0] = 104.0                                 # opens two daily swings away
    assert O.follow(W, np.array([2]), np.array([0]), H, np.array([SD]))["how"][0] == O.NOT_ENTERED
    assert one([*FLAT, 100, 107, 107, 107], fill=False)["how"] == O.NOT_OVER and one([*FLAT, 100], fill=False)["how"] == O.NOT_OVER
    assert one(FLAT, fill=False)["how"] == O.NOT_OVER


def test_both_levels_on_one_day_and_gaps():
    def day(o, h, l):
        W = world({"AAA": [100.0] * 40})
        for k, v in (("open", o), ("high", h), ("low", l)):
            W.a[k][5, 0] = v
        return O.follow(W, np.array([2]), np.array([0]), H, np.array([SD]))["how"][0]
    assert day(100, 110, 90) == O.STOP and day(108, 110, 90) == O.TARGET and day(94, 110, 90) == O.STOP


def test_the_same_answer_as_the_trades():
    """Levels of 1 and 0.75 units in trade/follow.py give the same endings, on prices with everything in them."""
    r = np.random.default_rng(4)
    T, n = 120, 60
    c = 100 * np.exp(np.cumsum(r.normal(0, .02, (T, n)), 0))
    c[r.random((T, n)) < .02] = NAN
    c[70:, :5] = NAN
    W = world({f"T{i:02d}": c[:, i] for i in range(n)}, lost=["T01", "T02"], doubt=[("T10", 50), ("T11", 65)])
    t, j = (v.ravel() for v in np.meshgrid(np.arange(20, 117), np.arange(n), indexing="ij"))
    y = O.follow(W, t, j, H, np.full(len(t), SD))
    x = F.enter(W, t, j, 1, H, "now")
    z = F.hold(W, t, j, 1, H, x, "usual", "target", target=1.0)
    over = t + H < T
    pairs = {(int(a), int(b)) for a, b in zip(y["how"][over], z["how"][over])}
    assert pairs <= {(O.TARGET, F.TARGET), (O.STOP, F.STOP), (O.EXPIRED, F.TIME), (O.LEFT, F.ENDED), (O.UNRESOLVED, F.UNRESOLVED), (O.HALTED, F.HALTED), (O.DOUBTFUL, F.DOUBT), (O.MISSING, F.TIME), (O.NOT_ENTERED, F.NEVER), (O.EXPIRED, F.RUNNING)} and len(pairs) >= 8
    assert R.STOPS["usual"][2] == O.DOWN
