from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_POLYMARKET_API_BASE = "https://gamma-api.polymarket.com"
DEFAULT_POLYMARKET_CLOB_BASE = "https://clob.polymarket.com"
DEFAULT_POLYMARKET_WS_URL = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
DEFAULT_KALSHI_API_BASE = "https://api.elections.kalshi.com/trade-api/v2"
DEFAULT_KALSHI_WS_URL = "wss://api.elections.kalshi.com/trade-api/ws/v2"
DEFAULT_OPENAI_API_BASE = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    app_env: str = "development"
    database_url: str = "sqlite:///./data/market_scanner.db"
    state_dir: Path = Path("./data")
    snapshot_dir: Path = Path("./fixtures/snapshots")
    log_level: str = "INFO"
    scan_interval_seconds: int = 30
    match_lookback_hours: int = 72
    top_candidates_per_market: int = 5
    min_equivalence_confidence: float = 0.82
    min_net_edge_bps: float = 40.0
    min_liquidity_score: float = 0.2
    max_rule_cache_age_seconds: int = 86400
    polymarket_api_base: str = DEFAULT_POLYMARKET_API_BASE
    polymarket_clob_base: str = DEFAULT_POLYMARKET_CLOB_BASE
    polymarket_ws_url: str = DEFAULT_POLYMARKET_WS_URL
    kalshi_api_base: str = DEFAULT_KALSHI_API_BASE
    kalshi_ws_url: str = DEFAULT_KALSHI_WS_URL
    openai_api_base: str = DEFAULT_OPENAI_API_BASE
    openai_api_key: str | None = None
    openai_model: str = DEFAULT_OPENAI_MODEL
    enable_llm: bool = True
    alert_webhook_url: str | None = None
    simulation_mode: bool = True
    polymarket_fee_bps: float = 0.0
    kalshi_fee_bps: float = 12.0
    default_slippage_bps: float = 8.0

    def __init__(self, **overrides):
        self.app_env = overrides.get("APP_ENV", overrides.get("app_env", os.getenv("APP_ENV", "development")))
        self.database_url = overrides.get("DATABASE_URL", overrides.get("database_url", os.getenv("DATABASE_URL", "sqlite:///./data/market_scanner.db")))
        self.state_dir = Path(overrides.get("STATE_DIR", overrides.get("state_dir", os.getenv("STATE_DIR", "./data"))))
        self.snapshot_dir = Path(overrides.get("SNAPSHOT_DIR", overrides.get("snapshot_dir", os.getenv("SNAPSHOT_DIR", "./fixtures/snapshots"))))
        self.log_level = overrides.get("LOG_LEVEL", overrides.get("log_level", os.getenv("LOG_LEVEL", "INFO")))
        self.scan_interval_seconds = int(overrides.get("SCAN_INTERVAL_SECONDS", overrides.get("scan_interval_seconds", os.getenv("SCAN_INTERVAL_SECONDS", 30))))
        self.match_lookback_hours = int(overrides.get("MATCH_LOOKBACK_HOURS", overrides.get("match_lookback_hours", os.getenv("MATCH_LOOKBACK_HOURS", 72))))
        self.top_candidates_per_market = int(overrides.get("TOP_CANDIDATES_PER_MARKET", overrides.get("top_candidates_per_market", os.getenv("TOP_CANDIDATES_PER_MARKET", 5))))
        self.min_equivalence_confidence = float(overrides.get("MIN_EQUIVALENCE_CONFIDENCE", overrides.get("min_equivalence_confidence", os.getenv("MIN_EQUIVALENCE_CONFIDENCE", 0.82))))
        self.min_net_edge_bps = float(overrides.get("MIN_NET_EDGE_BPS", overrides.get("min_net_edge_bps", os.getenv("MIN_NET_EDGE_BPS", 40.0))))
        self.min_liquidity_score = float(overrides.get("MIN_LIQUIDITY_SCORE", overrides.get("min_liquidity_score", os.getenv("MIN_LIQUIDITY_SCORE", 0.2))))
        self.max_rule_cache_age_seconds = int(overrides.get("MAX_RULE_CACHE_AGE_SECONDS", overrides.get("max_rule_cache_age_seconds", os.getenv("MAX_RULE_CACHE_AGE_SECONDS", 86400))))
        self.polymarket_api_base = overrides.get("POLYMARKET_API_BASE", overrides.get("polymarket_api_base", os.getenv("POLYMARKET_API_BASE", DEFAULT_POLYMARKET_API_BASE)))
        self.polymarket_clob_base = overrides.get("POLYMARKET_CLOB_BASE", overrides.get("polymarket_clob_base", os.getenv("POLYMARKET_CLOB_BASE", DEFAULT_POLYMARKET_CLOB_BASE)))
        self.polymarket_ws_url = overrides.get("POLYMARKET_WS_URL", overrides.get("polymarket_ws_url", os.getenv("POLYMARKET_WS_URL", DEFAULT_POLYMARKET_WS_URL)))
        self.kalshi_api_base = overrides.get("KALSHI_API_BASE", overrides.get("kalshi_api_base", os.getenv("KALSHI_API_BASE", DEFAULT_KALSHI_API_BASE)))
        self.kalshi_ws_url = overrides.get("KALSHI_WS_URL", overrides.get("kalshi_ws_url", os.getenv("KALSHI_WS_URL", DEFAULT_KALSHI_WS_URL)))
        self.openai_api_base = overrides.get("OPENAI_API_BASE", overrides.get("openai_api_base", os.getenv("OPENAI_API_BASE", DEFAULT_OPENAI_API_BASE)))
        self.openai_api_key = overrides.get("OPENAI_API_KEY", overrides.get("openai_api_key", os.getenv("OPENAI_API_KEY")))
        self.openai_model = overrides.get("OPENAI_MODEL", overrides.get("openai_model", os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)))
        self.enable_llm = bool(overrides.get("ENABLE_LLM", overrides.get("enable_llm", _get_bool("ENABLE_LLM", True))))
        self.alert_webhook_url = overrides.get("ALERT_WEBHOOK_URL", overrides.get("alert_webhook_url", os.getenv("ALERT_WEBHOOK_URL")))
        self.simulation_mode = bool(overrides.get("SIMULATION_MODE", overrides.get("simulation_mode", _get_bool("SIMULATION_MODE", True))))
        self.polymarket_fee_bps = float(overrides.get("POLYMARKET_FEE_BPS", overrides.get("polymarket_fee_bps", 0.0)))
        self.kalshi_fee_bps = float(overrides.get("KALSHI_FEE_BPS", overrides.get("kalshi_fee_bps", 12.0)))
        self.default_slippage_bps = float(overrides.get("DEFAULT_SLIPPAGE_BPS", overrides.get("default_slippage_bps", 8.0)))
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
