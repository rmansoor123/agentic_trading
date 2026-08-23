import textwrap
from barstore.config import load_config


def test_criteria_defaults_load():
    cfg = load_config("config.yaml")
    assert cfg.criteria["momentum"]["lookback"] == 252
    assert cfg.criteria["momentum"]["skip"] == 21
    assert cfg.criteria["stop_pct"] == 0.08
    assert cfg.criteria["target_r"] == 2.0
    assert cfg.criteria["risk_per_trade"] == 0.01
    assert cfg.criteria["filters"]["min_price"] == 5.0


def test_load_config_reads_fields_and_env_token(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(textwrap.dedent("""
        vendor: eodhd
        data_dir: ./data
        history_years: 20
        filters:
          min_price: 5.0
          min_dollar_volume: 1000000
        validation:
          max_daily_return: 0.5
    """))
    monkeypatch.setenv("EODHD_API_TOKEN", "secret-token")

    cfg = load_config(str(cfg_file))

    assert cfg.vendor == "eodhd"
    assert cfg.data_dir == "./data"
    assert cfg.history_years == 20
    assert cfg.min_price == 5.0
    assert cfg.min_dollar_volume == 1_000_000
    assert cfg.api_token == "secret-token"
    assert cfg.validation["max_daily_return"] == 0.5


def test_intraday_config_defaults():
    c = load_config("config.yaml").intraday
    assert c["opening_range_minutes"] == 30
    assert c["momentum_pct"] == 0.03
    assert c["volume_surge_mult"] == 2.0
    assert c["watchlist_size"] == 25


def test_indicators_config_defaults():
    c = load_config("config.yaml").indicators
    assert c["rsi"]["oversold"] == 30 and c["rsi"]["overbought"] == 70
    assert c["momentum"]["days"] == 63
    assert c["pe"]["cheap"] == 15


def test_scoring_config_defaults():
    cfg = load_config("config.yaml")
    assert cfg.scoring["top_n"] == 25
    assert cfg.scoring["category_weights"]["momentum"] == 1.0
    assert cfg.scoring["confidence"]["agreement_weight"] == 0.5
