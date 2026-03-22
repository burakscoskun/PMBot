from src.matching.candidate_generation import CandidateGenerator
from src.normalization.canonicalizer import MarketCanonicalizer


POLY = {
    "id": "poly-1",
    "question": "Will the Fed cut rates by June 30, 2026?",
    "description": "YES if the Federal Reserve officially announces at least one rate cut by June 30, 2026.",
    "rules": "Source: Federal Reserve statement archive.",
    "category": "macro",
    "endDate": "2026-06-30T23:59:00Z",
    "bestBid": 0.47,
    "bestAsk": 0.49,
}
KALSHI = {
    "ticker": "FEDCUT-JUN26",
    "title": "Fed cuts rates by June 2026?",
    "settlement_rules": "YES if an official Federal Reserve statement confirms at least one rate cut by June 30, 2026.",
    "category": "macro",
    "close_time": "2026-06-30T23:59:00Z",
    "yes_bid": 55,
    "yes_ask": 57,
    "status": "open",
}


def test_candidate_generator_returns_cross_venue_candidate() -> None:
    canonicalizer = MarketCanonicalizer()
    markets = [canonicalizer.normalize_polymarket(POLY), canonicalizer.normalize_kalshi(KALSHI)]
    candidates = CandidateGenerator(top_n=5).generate(markets)
    assert len(candidates) == 1
    assert candidates[0].deterministic_score >= 0.45
    assert "subject_similarity_high" in candidates[0].rationale or candidates[0].features.subject_similarity > 0.75
