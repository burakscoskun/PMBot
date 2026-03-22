from __future__ import annotations

from src.models.schemas import (
    CandidateMatch,
    CostEstimate,
    LLMComparisonResult,
    Opportunity,
    OpportunityClassification,
    SimilarityClass,
)
from src.pricing.fees import FeeModel
from src.pricing.slippage import SlippageModel


class ArbitrageEngine:
    """Computes conservative cross-venue opportunity metrics."""

    def __init__(self, fee_model: FeeModel, slippage_model: SlippageModel, min_confidence: float, min_edge_bps: float) -> None:
        self.fee_model = fee_model
        self.slippage_model = slippage_model
        self.min_confidence = min_confidence
        self.min_edge_bps = min_edge_bps

    def evaluate(self, candidate: CandidateMatch, llm_result: LLMComparisonResult) -> Opportunity:
        buy_market, sell_market = self._choose_sides(candidate)
        buy_price = buy_market.yes_ask or buy_market.yes_mid or 1.0
        sell_price = sell_market.yes_bid or sell_market.yes_mid or 0.0
        gross_edge_bps = (sell_price - buy_price) * 10000
        fee_bps = self.fee_model.estimate_bps(buy_market) + self.fee_model.estimate_bps(sell_market)
        slippage_bps = self.slippage_model.estimate_bps(buy_market) + self.slippage_model.estimate_bps(sell_market)
        net_edge_bps = gross_edge_bps - fee_bps - slippage_bps
        executable_notional = min(
            _top_size(buy_market.orderbook_depth.asks) or _top_size(buy_market.orderbook_depth.bids) or 0.0,
            _top_size(sell_market.orderbook_depth.bids) or _top_size(sell_market.orderbook_depth.asks) or 0.0,
            buy_market.liquidity or 0.0,
            sell_market.liquidity or 0.0,
        )
        expected_profit_per_100 = round(net_edge_bps / 100.0, 2)
        confidence = llm_result.confidence
        liquidity_score = self.slippage_model.liquidity_score(candidate.market_a, candidate.market_b)
        opportunity_score = round(max(net_edge_bps, 0.0) * confidence * liquidity_score, 2)
        classification = self._classify(net_edge_bps, llm_result)
        requires_manual_review = llm_result.similarity_class == SimilarityClass.AMBIGUOUS or confidence < self.min_confidence
        explanation = self._explain(candidate, llm_result, net_edge_bps, gross_edge_bps)
        reason_codes = self._reason_codes(llm_result, net_edge_bps, liquidity_score)
        return Opportunity(
            pair_key=f"{candidate.market_a.venue}:{candidate.market_a.market_id}|{candidate.market_b.venue}:{candidate.market_b.market_id}",
            market_a=candidate.market_a,
            market_b=candidate.market_b,
            llm_result=llm_result,
            classification=classification,
            confidence=confidence,
            liquidity_score=liquidity_score,
            opportunity_score=opportunity_score,
            cost_estimate=CostEstimate(
                fee_bps=round(fee_bps, 2),
                slippage_bps=round(slippage_bps, 2),
                gross_edge_bps=round(gross_edge_bps, 2),
                net_edge_bps=round(net_edge_bps, 2),
                executable_notional=round(executable_notional, 2),
                expected_profit_per_100=expected_profit_per_100,
            ),
            explanation=explanation,
            reason_codes=reason_codes,
            requires_manual_review=requires_manual_review,
            pricing_snapshot={
                candidate.market_a.venue: {"yes_bid": candidate.market_a.yes_bid, "yes_ask": candidate.market_a.yes_ask, "yes_mid": candidate.market_a.yes_mid},
                candidate.market_b.venue: {"yes_bid": candidate.market_b.yes_bid, "yes_ask": candidate.market_b.yes_ask, "yes_mid": candidate.market_b.yes_mid},
            },
        )

    def _choose_sides(self, candidate: CandidateMatch):
        market_a_price = candidate.market_a.yes_ask or candidate.market_a.yes_mid or 1.0
        market_b_price = candidate.market_b.yes_ask or candidate.market_b.yes_mid or 1.0
        if market_a_price <= market_b_price:
            return candidate.market_a, candidate.market_b
        return candidate.market_b, candidate.market_a

    def _classify(self, net_edge_bps: float, llm_result: LLMComparisonResult) -> OpportunityClassification:
        if llm_result.similarity_class == SimilarityClass.DIFFERENT:
            return OpportunityClassification.IGNORE
        if llm_result.identical and llm_result.confidence >= self.min_confidence and net_edge_bps >= self.min_edge_bps:
            return OpportunityClassification.LOCKED_IN_ARBITRAGE
        if llm_result.confidence >= self.min_confidence and net_edge_bps > 0:
            return OpportunityClassification.NEAR_ARBITRAGE
        if net_edge_bps > 0:
            return OpportunityClassification.DIRECTIONAL_DISLOCATION
        return OpportunityClassification.IGNORE

    def _explain(self, candidate: CandidateMatch, llm_result: LLMComparisonResult, net_edge_bps: float, gross_edge_bps: float) -> str:
        return (
            f"{candidate.market_a.venue} vs {candidate.market_b.venue}: gross spread {gross_edge_bps:.1f} bps, "
            f"net edge {net_edge_bps:.1f} bps after costs. LLM class={llm_result.similarity_class}, "
            f"confidence={llm_result.confidence:.2f}. {llm_result.short_explanation}"
        )

    def _reason_codes(self, llm_result: LLMComparisonResult, net_edge_bps: float, liquidity_score: float) -> list[str]:
        codes = [llm_result.similarity_class]
        if net_edge_bps >= self.min_edge_bps:
            codes.append("net_edge_above_threshold")
        if liquidity_score < 0.2:
            codes.append("thin_liquidity")
        if llm_result.hidden_risk_flags:
            codes.extend(llm_result.hidden_risk_flags)
        return codes


def _top_size(levels) -> float | None:
    if not levels:
        return None
    return float(levels[0].size)
