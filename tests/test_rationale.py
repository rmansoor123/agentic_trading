"""Task 6: deterministic rationale from signal rules + contributions."""
from barstore.report.rationale import build_rationale


def test_rationale_momentum_and_trend_lines():
    rules = {"momentum": {"return": 0.34, "rank_pct": 0.92},
             "ma_crossover": {"spread_pct": 4.2, "fast_ma": 1, "slow_ma": 1},
             "mean_reversion": {"z": -0.3}}
    contribs = {"momentum": 100.0, "ma_crossover": 64.0, "mean_reversion": 0.0}
    out = build_rationale(rules, contribs, "BUY")
    assert any("top 8%" in l and "+34" in l for l in out["lines"])       # 1 - rank_pct
    assert any("4.2% above" in l for l in out["lines"])
    assert "momentum" in out["synthesis"].lower()


def test_rationale_strength_labels_from_contribution():
    rules = {"momentum": {"return": 0.10, "rank_pct": 0.80}}
    strong = build_rationale(rules, {"momentum": 90.0}, "BUY")["lines"][0]
    weak = build_rationale(rules, {"momentum": 20.0}, "BUY")["lines"][0]
    assert "strong" in strong and "weak" in weak


def test_rationale_mean_reversion_and_sell():
    rules = {"mean_reversion": {"z": 2.4}, "momentum": {"return": -0.2, "rank_pct": 0.05}}
    out = build_rationale(rules, {"mean_reversion": 60.0, "momentum": -80.0}, "SELL")
    assert any("overbought" in l for l in out["lines"])
    assert any("bottom 5%" in l for l in out["lines"])
    assert "sell" in out["synthesis"].lower()
