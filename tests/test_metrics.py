from barstore.eval import metrics


def test_returns_from_equity():
    r = metrics.returns_from_equity([100, 110, 121])
    assert len(r) == 2
    assert all(abs(x - 0.1) < 1e-9 for x in r)


def test_cagr():
    assert abs(metrics.cagr([100, 110], periods_per_year=1) - 0.1) < 1e-9


def test_sharpe_known_series():
    # returns [0.01, 0.03]: mean 0.02, pstdev 0.01, ppy 1 -> 2.0
    assert abs(metrics.sharpe([0.01, 0.03], rf=0.0, periods_per_year=1) - 2.0) < 1e-9


def test_sortino_matches_formula():
    # returns [0.04, -0.02], ppy 1: mean 0.01, downside dev sqrt(0.0002)
    expected = 0.01 / (0.0002 ** 0.5)
    assert abs(metrics.sortino([0.04, -0.02], rf=0.0, periods_per_year=1) - expected) < 1e-9


def test_max_drawdown():
    assert abs(metrics.max_drawdown([100, 120, 90]) - 0.25) < 1e-9


def test_exposure():
    assert abs(metrics.exposure([100, 100], [50, 100]) - 0.75) < 1e-9


def test_turnover():
    assert metrics.turnover(2000.0, 1000.0) == 2.0
