from src.config.settings import Settings
from src.matching.candidate_generation import CandidateGenerator
from src.models.schemas import LLMComparisonResult, SimilarityClass
from src.normalization.canonicalizer import MarketCanonicalizer
from src.pricing.arb_engine import ArbitrageEngine
from src.pricing.fees import FeeModel
from src.pricing.slippage import SlippageModel


POLY = {
    "id": "poly-1",
    "question": "Will the Fed cut rates by June 30, 2026?",
    "description": "YES if the Federal Reserve officially announces at least one rate cut by June 30, 2026.",
    "rules": "Source: Federal Reserve statement archive.",
    "category": "macro",
    "endDate": "2026-06-30T23:59:00Z",
    "bestBid": 0.47,
    "bestAsk": 0.49,
    "liquidity": 8000,
    "orderbook": {"bids": [[0.47, 1200]], "asks": [[0.49, 1500]]},
}
KALSHI = {
    "ticker": "FEDCUT-JUN26",
    "title": "Fed cuts rates by June 2026?",
    "settlement_rules": "YES if an official Federal Reserve statement confirms at least one rate cut by June 30, 2026.",
    "category": "macro",
    "close_time": "2026-06-30T23:59:00Z",
    "yes_bid": 55,
    "yes_ask": 57,
    "liquidity": 15000,
    "orderbook": {"bids": [[55, 1800]], "asks": [[57, 1400]]},
    "status": "open",
}


def test_arb_engine_classifies_positive_identical_edge() -> None:
    settings = Settings(ENABLE_LLM=False)
    canonicalizer = MarketCanonicalizer()
    markets = [canonicalizer.normalize_polymarket(POLY, POLY["orderbook"]), canonicalizer.normalize_kalshi(KALSHI, KALSHI["orderbook"])]
    candidate = CandidateGenerator(top_n=5).generate(markets)[0]
    result = LLMComparisonResult(
        identical=True,
        similarity_class=SimilarityClass.IDENTICAL,
        confidence=0.95,
        key_differences=[],
        hidden_risk_flags=[],
        normalized_market_a=markets[0].parsed_rules,
        normalized_market_b=markets[1].parsed_rules,
        short_explanation="Contracts resolve from the same Fed statement archive and share the same cutoff.",
    )
    opportunity = ArbitrageEngine(FeeModel(settings), SlippageModel(settings), 0.82, 40).evaluate(candidate, result)
    assert opportunity.cost_estimate.gross_edge_bps > 0
    assert opportunity.classification.value in {"locked_in_arbitrage", "near_arbitrage"}
    assert opportunity.opportunity_score > 0
