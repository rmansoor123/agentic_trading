import os
from dataclasses import dataclass, field

import yaml


@dataclass
class Config:
    vendor: str
    data_dir: str
    history_years: int
    min_price: float
    min_dollar_volume: float
    api_token: str
    validation: dict = field(default_factory=dict)
    criteria: dict = field(default_factory=dict)
    intraday: dict = field(default_factory=dict)
    indicators: dict = field(default_factory=dict)
    scoring: dict = field(default_factory=dict)
    leads: dict = field(default_factory=dict)
    market_map: dict = field(default_factory=dict)
    live: dict = field(default_factory=dict)


def load_config(path: str) -> Config:
    with open(path) as f:
        raw = yaml.safe_load(f)
    filters = raw.get("filters", {})
    return Config(
        vendor=raw["vendor"],
        data_dir=raw["data_dir"],
        history_years=int(raw["history_years"]),
        min_price=float(filters.get("min_price", 0.0)),
        min_dollar_volume=float(filters.get("min_dollar_volume", 0.0)),
        api_token=os.environ.get("EODHD_API_TOKEN", ""),
        validation=raw.get("validation", {}),
        criteria=raw.get("criteria", {}),
        intraday=raw.get("intraday", {}),
        indicators=raw.get("indicators", {}),
        scoring=raw.get("scoring", {}),
        leads=raw.get("leads", {}),
        live=raw.get("live", {}),
        market_map=raw.get("market_map", {}),
    )
