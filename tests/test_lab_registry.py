import pytest

from barstore.lab.registry import (ALL_HORIZONS, BUCKET_HORIZONS, Registry, SIDES,
                                   Signal)


def _sig(name="s", orientation=1, family="price_volume", column="c"):
    return Signal(name=name, family=family, orientation=orientation, column=column,
                  rationale="why")


def test_bucket_horizons_match_the_spec():
    assert BUCKET_HORIZONS == {2: (2, (1, 3)), 3: (5, (3, 10)), 4: (21, (10, 30)),
                               5: (63, (42, 90)), 6: (126, (90, 180)), 7: (252, (180,))}
    assert ALL_HORIZONS == (1, 2, 3, 5, 10, 21, 30, 42, 63, 90, 126, 180, 252)
    assert SIDES == ("long", "short")


def test_signal_rejects_bad_orientation_and_family():
    with pytest.raises(ValueError):
        _sig(orientation=0)
    with pytest.raises(ValueError):
        _sig(family="astrology")


def test_registry_registers_lists_and_rejects_duplicates():
    r = Registry()
    r.register(_sig("a", column="x"))
    r.register(_sig("b", orientation=-1, column="x"))
    r.register(_sig("c", column="y"))
    assert [s.name for s in r.all()] == ["a", "b", "c"]
    assert r.get("b").orientation == -1
    assert r.columns() == ["x", "y"]
    assert len(r) == 3
    with pytest.raises(ValueError):
        r.register(_sig("a"))
