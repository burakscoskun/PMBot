from __future__ import annotations

import json
from textwrap import dedent

from src.clients.llm_client import LLMClient
from src.config.settings import Settings
from src.models.schemas import CandidateMatch, LLMComparisonResult, SimilarityClass
from src.storage.repository import Repository


PROMPT_TEMPLATE = dedent(
    """
    Compare the following two prediction market contracts. Focus on settlement rules, official source,
    cut-off timestamps, timezones, revisions, void clauses, and YES/NO orientation.

    Contract A:
    venue: {venue_a}
    title: {title_a}
    description: {description_a}
    rules: {rules_a}
    parsed: {parsed_a}

    Contract B:
    venue: {venue_b}
    title: {title_b}
    description: {description_b}
    rules: {rules_b}
    parsed: {parsed_b}

    Return strict JSON with exactly these keys:
    {{
      "identical": boolean,
      "similarity_class": "identical" | "economically_equivalent_with_small_basis_risk" | "ambiguous" | "different",
      "confidence": number,
      "key_differences": [string],
      "hidden_risk_flags": [string],
      "normalized_market_a": {{
        "subject": string,
        "metric": string,
        "operator": string,
        "threshold": string,
        "measurement_window": string,
        "cutoff_time": string,
        "timezone": string,
        "resolution_source": string,
        "special_conditions": [string]
      }},
      "normalized_market_b": {{
        "subject": string,
        "metric": string,
        "operator": string,
        "threshold": string,
        "measurement_window": string,
        "cutoff_time": string,
        "timezone": string,
        "resolution_source": string,
        "special_conditions": [string]
      }},
      "short_explanation": string
    }}

    Be conservative. If uncertain, set similarity_class to "ambiguous", identical=false, and explain the risk.
    Highlight hidden basis risk such as first-print vs revised-print, local time vs UTC, official source mismatch,
    and threshold-boundary differences like >50.0 vs >=50.0.
    """
).strip()


class LLMAdjudicator:
    """Uses deterministic caching and strict JSON validation for semantic rule comparison."""

    def __init__(self, settings: Settings, repository: Repository, llm_client: LLMClient | None = None) -> None:
        self.settings = settings
        self.repository = repository
        self.llm_client = llm_client

    async def adjudicate(self, candidate: CandidateMatch) -> LLMComparisonResult:
        pair_key = self._pair_key(candidate)
        cached = await self.repository.get_cached_rule_comparison(pair_key, self.settings.max_rule_cache_age_seconds)
        if cached is not None:
            return cached

        if not self.settings.enable_llm or self.llm_client is None:
            fallback = self._fallback_ambiguous(candidate)
            await self.repository.cache_rule_comparison(pair_key, fallback)
            return fallback

        prompt = self.build_prompt(candidate)
        last_error: Exception | None = None
        for _ in range(3):
            try:
                raw = await self.llm_client.compare_rules(prompt)
                result = LLMComparisonResult.model_validate(raw)
                await self.repository.cache_rule_comparison(pair_key, result)
                return result
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                last_error = exc
                prompt += "\n\nThe previous response was invalid. Return valid JSON only."
        fallback = self._fallback_ambiguous(candidate, error=last_error)
        await self.repository.cache_rule_comparison(pair_key, fallback)
        return fallback

    def build_prompt(self, candidate: CandidateMatch) -> str:
        return PROMPT_TEMPLATE.format(
            venue_a=candidate.market_a.venue,
            title_a=candidate.market_a.title,
            description_a=candidate.market_a.description,
            rules_a=candidate.market_a.raw_rules,
            parsed_a=candidate.market_a.parsed_rules.model_dump_json(),
            venue_b=candidate.market_b.venue,
            title_b=candidate.market_b.title,
            description_b=candidate.market_b.description,
            rules_b=candidate.market_b.raw_rules,
            parsed_b=candidate.market_b.parsed_rules.model_dump_json(),
        )

    def _fallback_ambiguous(self, candidate: CandidateMatch, error: Exception | None = None) -> LLMComparisonResult:
        explanation = "LLM disabled or invalid response; manual review required."
        if error is not None:
            explanation += f" Last error: {error}."
        return LLMComparisonResult(
            identical=False,
            similarity_class=SimilarityClass.AMBIGUOUS,
            confidence=min(candidate.deterministic_score, 0.5),
            key_differences=["llm_unavailable_or_invalid"],
            hidden_risk_flags=["manual_review_required"],
            normalized_market_a=candidate.market_a.parsed_rules,
            normalized_market_b=candidate.market_b.parsed_rules,
            short_explanation=explanation,
        )

    def _pair_key(self, candidate: CandidateMatch) -> str:
        return f"{candidate.market_a.venue}:{candidate.market_a.market_id}|{candidate.market_b.venue}:{candidate.market_b.market_id}"
