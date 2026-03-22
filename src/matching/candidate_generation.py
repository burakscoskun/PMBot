from __future__ import annotations

from datetime import timezone
from itertools import product
from difflib import SequenceMatcher

from src.models.schemas import CandidateMatch, MatchFeatures, NormalizedMarket, OutcomeType, Venue


class CandidateGenerator:
    """Generates conservative cross-venue candidate pairs."""

    def __init__(self, top_n: int = 5, max_date_distance_hours: int = 72) -> None:
        self.top_n = top_n
        self.max_date_distance_hours = max_date_distance_hours

    def generate(self, markets: list[NormalizedMarket]) -> list[CandidateMatch]:
        venue_a = [market for market in markets if market.venue == Venue.POLYMARKET]
        venue_b = [market for market in markets if market.venue == Venue.KALSHI]
        candidates: list[CandidateMatch] = []
        for market_a, market_b in product(venue_a, venue_b):
            if not self._eligible(market_a, market_b):
                continue
            features = self._features(market_a, market_b)
            deterministic_score = self._score(features)
            if deterministic_score < 0.45:
                continue
            candidates.append(
                CandidateMatch(
                    market_a=market_a,
                    market_b=market_b,
                    features=features,
                    deterministic_score=deterministic_score,
                    combined_score=deterministic_score,
                    rationale=self._rationale(features),
                )
            )
        return sorted(candidates, key=lambda item: item.deterministic_score, reverse=True)[: self.top_n * max(1, len(venue_a))]

    def _eligible(self, market_a: NormalizedMarket, market_b: NormalizedMarket) -> bool:
        if market_a.outcome_type != OutcomeType.BINARY or market_b.outcome_type != OutcomeType.BINARY:
            return False
        if market_a.status != "open" or market_b.status != "open":
            return False
        if market_a.category and market_b.category and similarity(market_a.category, market_b.category) < 0.6:
            return False
        return True

    def _features(self, market_a: NormalizedMarket, market_b: NormalizedMarket) -> MatchFeatures:
        return MatchFeatures(
            category_match=bool(market_a.category and market_b.category and similarity(market_a.category, market_b.category) >= 0.85),
            date_distance_hours=self._date_distance_hours(market_a, market_b),
            subject_similarity=similarity(market_a.parsed_rules.subject or market_a.title, market_b.parsed_rules.subject or market_b.title),
            title_similarity=similarity(market_a.title, market_b.title),
            rule_similarity=similarity(market_a.raw_rules or market_a.title, market_b.raw_rules or market_b.title),
            threshold_match=(market_a.parsed_rules.threshold or "") == (market_b.parsed_rules.threshold or ""),
            operator_match=(market_a.parsed_rules.operator or "") == (market_b.parsed_rules.operator or ""),
            timezone_match=(market_a.parsed_rules.timezone or market_a.timezone or "UTC") == (market_b.parsed_rules.timezone or market_b.timezone or "UTC"),
            resolution_source_match=bool(
                market_a.parsed_rules.resolution_source and market_b.parsed_rules.resolution_source
                and similarity(market_a.parsed_rules.resolution_source, market_b.parsed_rules.resolution_source) >= 0.85
            ),
            orientation_same=True,
        )

    def _score(self, features: MatchFeatures) -> float:
        date_score = 0.0
        if features.date_distance_hours is not None:
            date_score = max(0.0, 1.0 - (features.date_distance_hours / self.max_date_distance_hours))
        return round(
            0.15 * float(features.category_match)
            + 0.15 * date_score
            + 0.2 * features.subject_similarity
            + 0.15 * features.title_similarity
            + 0.15 * features.rule_similarity
            + 0.1 * float(features.threshold_match)
            + 0.05 * float(features.operator_match)
            + 0.025 * float(features.timezone_match)
            + 0.025 * float(features.resolution_source_match),
            4,
        )

    def _rationale(self, features: MatchFeatures) -> list[str]:
        rationale: list[str] = []
        if features.category_match:
            rationale.append("category_match")
        if features.threshold_match:
            rationale.append("threshold_match")
        if features.operator_match:
            rationale.append("operator_match")
        if features.timezone_match:
            rationale.append("timezone_match")
        if features.subject_similarity > 0.8:
            rationale.append("subject_similarity_high")
        if features.rule_similarity > 0.8:
            rationale.append("rule_similarity_high")
        return rationale

    def _date_distance_hours(self, market_a: NormalizedMarket, market_b: NormalizedMarket) -> float | None:
        date_a = market_a.parsed_rules.event_date or market_a.expiry_time
        date_b = market_b.parsed_rules.event_date or market_b.expiry_time
        if not date_a or not date_b:
            return None
        if date_a.tzinfo is None:
            date_a = date_a.replace(tzinfo=timezone.utc)
        if date_b.tzinfo is None:
            date_b = date_b.replace(tzinfo=timezone.utc)
        return abs((date_a - date_b).total_seconds()) / 3600.0


def similarity(left: str, right: str) -> float:
    left_tokens = " ".join(sorted(set(left.lower().split())))
    right_tokens = " ".join(sorted(set(right.lower().split())))
    return SequenceMatcher(None, left_tokens, right_tokens).ratio()
