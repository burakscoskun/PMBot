from __future__ import annotations

from src.models.schemas import CandidateMatch


class RuleSimilarityEngine:
    """Applies deterministic settlement-rule risk checks before LLM adjudication."""

    def assess(self, candidate: CandidateMatch) -> tuple[float, list[str]]:
        score = candidate.deterministic_score
        risk_flags: list[str] = []
        a = candidate.market_a.parsed_rules
        b = candidate.market_b.parsed_rules

        if (a.timezone or candidate.market_a.timezone) != (b.timezone or candidate.market_b.timezone):
            score -= 0.15
            risk_flags.append("timezone_mismatch")
        if (a.operator or "") != (b.operator or ""):
            score -= 0.15
            risk_flags.append("operator_mismatch")
        if (a.threshold or "") != (b.threshold or ""):
            score -= 0.12
            risk_flags.append("threshold_mismatch")
        if a.resolution_source and b.resolution_source and a.resolution_source.lower() != b.resolution_source.lower():
            score -= 0.12
            risk_flags.append("resolution_source_mismatch")
        if set(a.special_conditions).symmetric_difference(set(b.special_conditions)):
            score -= 0.08
            risk_flags.append("special_condition_mismatch")
        if candidate.market_a.outcome_type != candidate.market_b.outcome_type:
            score = 0.0
            risk_flags.append("outcome_type_mismatch")
        return max(score, 0.0), risk_flags
