from barstore.scoring.composite import score_universe, FACTOR_SPEC

_W = {c: 1.0 for c in ["trend", "momentum", "volume", "volatility",
                       "value", "quality_growth", "analyst"]}
_CONF = {"agreement_weight": 0.5, "strength_weight": 0.5, "neutral_z": 0.25}

def _matrix():
    # three tickers; GOOD strong on every +orientation factor, BAD the opposite
    good = {"trend_template": 1.0, "mom_1m": 0.2, "roe": 0.4, "pe": 5.0}
    mid = {"trend_template": 0.5, "mom_1m": 0.0, "roe": 0.1, "pe": 20.0}
    bad = {"trend_template": 0.0, "mom_1m": -0.2, "roe": -0.1, "pe": 60.0}
    return {"GOOD": good, "MID": mid, "BAD": bad}

def test_good_outranks_bad():
    out = score_universe(_matrix(), _W, _CONF)
    assert out["GOOD"]["composite"] > out["MID"]["composite"] > out["BAD"]["composite"]

def test_cheap_pe_is_bullish_contribution():
    out = score_universe(_matrix(), _W, _CONF)
    # pe orientation is -1 (cheap = bullish) -> GOOD (pe=5) has positive pe contribution
    assert out["GOOD"]["contributions"]["pe"] > 0

def test_direction_and_confidence_bounds():
    out = score_universe(_matrix(), _W, _CONF)
    assert out["GOOD"]["direction"] == "BUY" and out["BAD"]["direction"] == "SELL"
    for r in out.values():
        assert 0.0 <= r["confidence"] <= 100.0

def test_missing_factor_is_neutral():
    m = {"A": {"mom_1m": 0.1}, "B": {"mom_1m": -0.1}}   # only one factor present
    out = score_universe(m, _W, _CONF)
    assert set(out) == {"A", "B"}
    assert out["A"]["composite"] > out["B"]["composite"]

def test_factor_spec_orientations():
    orient = {name: o for name, _cat, o, _n in FACTOR_SPEC}
    assert orient["pe"] == -1 and orient["rsi"] == -1 and orient["roe"] == 1
    assert orient["trend_template"] == 1 and orient["mom_1m"] == 1

def test_atr_pct_not_scored():
    assert all(name != "atr_pct" for name, *_ in FACTOR_SPEC)

def test_percentiles_ties_are_averaged():
    from barstore.scoring.composite import _percentiles
    r = _percentiles({"a": 1.0, "b": 1.0, "c": 3.0})
    assert r["a"] == r["b"]        # tied values share a rank
    assert r["c"] > r["a"]
