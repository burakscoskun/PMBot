import asyncio
from pathlib import Path

from src.config.settings import Settings
from src.matching.candidate_generation import CandidateGenerator
from src.matching.llm_adjudicator import LLMAdjudicator
from src.normalization.canonicalizer import MarketCanonicalizer
from src.storage.repository import Repository


class DummyLLMClient:
    def __init__(self) -> None:
        self.calls = 0

    async def compare_rules(self, prompt: str):
        self.calls += 1
        return {
            "identical": True,
            "similarity_class": "identical",
            "confidence": 0.91,
            "key_differences": [],
            "hidden_risk_flags": [],
            "normalized_market_a": {
                "subject": "Fed cuts",
                "metric": "rates",
                "operator": ">=",
                "threshold": "1",
                "measurement_window": "by",
                "cutoff_time": "2026-06-30T23:59:00Z",
                "timezone": "ET",
                "resolution_source": "Federal Reserve",
                "special_conditions": []
            },
            "normalized_market_b": {
                "subject": "Fed cuts",
                "metric": "rates",
                "operator": ">=",
                "threshold": "1",
                "measurement_window": "by",
                "cutoff_time": "2026-06-30T23:59:00Z",
                "timezone": "ET",
                "resolution_source": "Federal Reserve",
                "special_conditions": []
            },
            "short_explanation": "Same underlying event and same official source."
        }


def test_adjudicator_uses_cache(tmp_path: Path) -> None:
    settings = Settings(
        DATABASE_URL=f"sqlite+aiosqlite:///{tmp_path / 'cache.db'}",
        ENABLE_LLM=True,
        MAX_RULE_CACHE_AGE_SECONDS=1000,
    )
    repository = Repository(settings.database_url)
    asyncio.run(repository.initialize())
    canonicalizer = MarketCanonicalizer()
    poly = canonicalizer.normalize_polymarket(
        {
            "id": "poly-1",
            "question": "Will the Fed cut rates by June 30, 2026?",
            "description": "YES if the Federal Reserve officially announces at least one rate cut by June 30, 2026.",
            "rules": "Source: Federal Reserve statement archive.",
            "category": "macro",
            "endDate": "2026-06-30T23:59:00Z",
            "bestBid": 0.47,
            "bestAsk": 0.49,
        }
    )
    kalshi = canonicalizer.normalize_kalshi(
        {
            "ticker": "FEDCUT-JUN26",
            "title": "Fed cuts rates by June 2026?",
            "settlement_rules": "YES if an official Federal Reserve statement confirms at least one rate cut by June 30, 2026.",
            "category": "macro",
            "close_time": "2026-06-30T23:59:00Z",
            "yes_bid": 55,
            "yes_ask": 57,
            "status": "open",
        }
    )
    candidate = CandidateGenerator().generate([poly, kalshi])[0]
    llm = DummyLLMClient()
    adjudicator = LLMAdjudicator(settings, repository, llm)

    first = asyncio.run(adjudicator.adjudicate(candidate))
    second = asyncio.run(adjudicator.adjudicate(candidate))

    assert first.identical is True
    assert second.identical is True
    assert llm.calls == 1
