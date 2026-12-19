from collections import Counter

from barstore.lab.catalog import AMBIGUOUS_COLUMNS, default_registry


def test_catalog_has_unique_names_and_both_orientations_for_ambiguous_metrics():
    reg = default_registry()
    assert len(reg) == 49          # 23 one-way + 8 ambiguous x 2 + 10 leaders
    by_col: dict[str, set[int]] = {}
    for s in reg.all():
        by_col.setdefault(s.column, set()).add(s.orientation)
    for col in AMBIGUOUS_COLUMNS:
        assert by_col[col] == {1, -1}, col


def test_catalog_covers_the_new_families():
    fams = Counter(s.family for s in default_registry().all())
    assert fams["lottery"] == 3 and fams["liquidity"] == 1
    assert fams["price_volume"] >= 30


def test_lottery_signals_are_declared_as_underperformers():
    reg = default_registry()
    for name in ("max_daily_return", "idiosyncratic_vol", "return_skew"):
        assert reg.get(name).orientation == -1


def test_exact_duplicate_column_is_not_registered():
    # dist_52w_high is stored as an exact copy of drawdown_from_high
    assert "dist_52w_high" not in default_registry().columns()
