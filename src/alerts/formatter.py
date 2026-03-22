from __future__ import annotations

import json

from src.models.schemas import AlertPayload, Opportunity, OpportunityClassification


class AlertFormatter:
    def format(self, opportunity: Opportunity) -> AlertPayload:
        severity = self._severity(opportunity.classification)
        message = (
            f"[{opportunity.classification}] {opportunity.market_a.title} <-> {opportunity.market_b.title}\n"
            f"Pair: {opportunity.market_a.venue}:{opportunity.market_a.market_id} vs {opportunity.market_b.venue}:{opportunity.market_b.market_id}\n"
            f"Net edge: {opportunity.cost_estimate.net_edge_bps:.1f} bps | Profit per $100: ${opportunity.cost_estimate.expected_profit_per_100:.2f}\n"
            f"Confidence: {opportunity.confidence:.2f} | Liquidity score: {opportunity.liquidity_score:.2f} | Opportunity score: {opportunity.opportunity_score:.2f}\n"
            f"Rule summary: {opportunity.llm_result.short_explanation if opportunity.llm_result else 'n/a'}\n"
            f"Risk flags: {', '.join(opportunity.llm_result.hidden_risk_flags) if opportunity.llm_result else 'none'}\n"
            f"Manual review: {'yes' if opportunity.requires_manual_review else 'no'}\n"
            f"URLs: {opportunity.market_a.url} | {opportunity.market_b.url}"
        )
        json_payload = json.loads(opportunity.model_dump_json())
        return AlertPayload(message=message, json_payload=json_payload, severity=severity)

    def _severity(self, classification: OpportunityClassification) -> str:
        if classification == OpportunityClassification.LOCKED_IN_ARBITRAGE:
            return "critical"
        if classification == OpportunityClassification.NEAR_ARBITRAGE:
            return "warning"
        return "info"
