"""The order of the board: compared only with its own kind, no mixed score, every place explained."""
import pandas as pd

from barstore.alpha import rank as K


def q(*rows):
    return pd.DataFrame([dict(zip(("ticker", "class", "ready", "order", "side", "kind", "h", "usable"), (*r, *("buy", "leader", 42, 0)[len(r) - 4:]))) for r in rows])


def test_class_first_then_readiness_then_engines():
    x = K.rank(q(("A", "research", "ready", .49), ("B", "paper", "deteriorating", .1), ("C", "paper", "ready", .2), ("D", "paper", "ready", .3), ("E", "paper", "forming", .45))).set_index("ticker")
    assert x["rank"].to_dict() == {"D": 1, "C": 2, "E": 3, "B": 4, "A": 5} and set(x["of"]) == {5}
    assert x.at["D", "why"] == "Above C: its engines place it at 80 of 100, C at 70" and "Below D: its engines place it at 70 of 100, D at 80; Above E: ready against forming" == x.at["C", "why"]
    assert x.at["A", "why"].startswith("Below B: A has weaker evidence, its past cases did not pay") and "Above A: A has weaker evidence" in x.at["B", "why"]


def test_only_its_own_kind_is_compared():
    x = K.rank(q(("A", "paper", "ready", .4), ("A", "paper", "ready", .4, "buy", "momentum", 63, 0), ("B", "research", "ready", .1, "short", "leader", 42, 0), ("C", "research", "ready", .4, "buy", "momentum", 63, 0)))
    assert x["of"].tolist() == [1, 2, 1, 2] and x["rank"].tolist() == [1, 1, 1, 2] and x["why"][0] == "The only one of its kind tonight"


def test_a_condition_counts_only_when_usable():
    rows = [("A", "paper", "forming", .1, "buy", "leader", 42, 1), ("B", "paper", "ready", .4, "buy", "leader", 42, -1)]
    assert K.rank(q(*rows))["rank"].tolist() == [1, 2]
    assert K.rank(q(*[(*r[:7], 0) for r in rows]))["rank"].tolist() == [2, 1]


def test_ready_ones_are_always_on_the_page_and_nothing_fills_it():
    far = [(f"F{i}", "paper", "too extended", .5 - i / 100) for i in range(8)]
    x = q(*far, ("R", "research", "ready", .0), ("O", "observation", "ready", .5))
    on = x[K.shown(x, 6)]["ticker"].tolist()
    assert on == [f"F{i}" for i in range(6)] + ["R"]
    assert not K.shown(q(("O", "observation", "ready", .5)), 6).any()


def test_views():
    assert [K.view(s) for s in ("ready", "approaching", "too extended", "reports first", "forming", "deteriorating", "invalidated", "expired")] == ["ready", *["approaching"] * 3, "forming", *["gone"] * 3]
    assert K.view("ready", "watch") == "forming" and K.view("invalidated", "watch") == "gone"


def test_an_empty_evening():
    x = q(("A", "paper", "ready", .4)).iloc[:0]
    assert K.rank(x).empty and not len(K.shown(x, 6))
