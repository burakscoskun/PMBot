from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from src.alerts.dispatcher import AlertDispatcher
from src.alerts.formatter import AlertFormatter
from src.clients.kalshi_client import KalshiClient
from src.clients.llm_client import LLMClient
from src.clients.polymarket_client import PolymarketClient
from src.config.settings import get_settings
from src.matching.candidate_generation import CandidateGenerator
from src.matching.llm_adjudicator import LLMAdjudicator
from src.matching.rule_similarity import RuleSimilarityEngine
from src.normalization.canonicalizer import MarketCanonicalizer
from src.pricing.arb_engine import ArbitrageEngine
from src.pricing.fees import FeeModel
from src.pricing.slippage import SlippageModel
from src.storage.repository import Repository


def configure_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s %(message)s")


async def load_snapshot(name: str, snapshot_dir: Path) -> list[dict[str, Any]]:
    path = snapshot_dir / name
    return json.loads(path.read_text())


async def scan_once() -> list[dict[str, Any]]:
    settings = get_settings()
    configure_logging(settings.log_level)
    log = logging.getLogger("pmbot")
    repository = Repository(settings.database_url)
    await repository.initialize()
    canonicalizer = MarketCanonicalizer()
    polymarket_client = PolymarketClient(settings)
    kalshi_client = KalshiClient(settings)
    llm_client = LLMClient(settings) if settings.enable_llm and settings.openai_api_key else None
    candidate_generator = CandidateGenerator(settings.top_candidates_per_market, settings.match_lookback_hours)
    similarity_engine = RuleSimilarityEngine()
    adjudicator = LLMAdjudicator(settings, repository, llm_client)
    arb_engine = ArbitrageEngine(FeeModel(settings), SlippageModel(settings), settings.min_equivalence_confidence, settings.min_net_edge_bps)
    formatter = AlertFormatter()
    dispatcher = AlertDispatcher(settings.alert_webhook_url)

    try:
        if settings.simulation_mode:
            poly_raw = await load_snapshot("polymarket_markets.json", settings.snapshot_dir)
            kalshi_raw = await load_snapshot("kalshi_markets.json", settings.snapshot_dir)
        else:
            poly_raw, kalshi_raw = await asyncio.gather(polymarket_client.fetch_active_markets(), kalshi_client.fetch_active_markets())

        normalized = []
        for payload in poly_raw:
            market = canonicalizer.normalize_polymarket(payload, orderbook=payload.get("orderbook"))
            await repository.upsert_market(market)
            normalized.append(market)
        for payload in kalshi_raw:
            market = canonicalizer.normalize_kalshi(payload, orderbook=payload.get("orderbook"))
            await repository.upsert_market(market)
            normalized.append(market)

        candidates = candidate_generator.generate(normalized)
        log.info("candidate_generation_complete count=%s", len(candidates))

        alerts: list[dict[str, Any]] = []
        for candidate in candidates:
            adjusted_score, risk_flags = similarity_engine.assess(candidate)
            candidate.combined_score = adjusted_score
            candidate.rationale.extend(risk_flags)
            llm_result = await adjudicator.adjudicate(candidate)
            opportunity = arb_engine.evaluate(candidate, llm_result)
            if (
                opportunity.confidence >= settings.min_equivalence_confidence
                and opportunity.cost_estimate.net_edge_bps >= settings.min_net_edge_bps
                and opportunity.liquidity_score >= settings.min_liquidity_score
                and not opportunity.requires_manual_review
            ):
                await repository.store_opportunity(opportunity)
                alert = formatter.format(opportunity)
                await dispatcher.dispatch(alert)
                alerts.append(alert.json_payload)
        return alerts
    finally:
        await polymarket_client.aclose()
        await kalshi_client.aclose()
        if llm_client:
            await llm_client.aclose()
        await dispatcher.aclose()


async def run_forever() -> None:
    settings = get_settings()
    while True:
        await scan_once()
        await asyncio.sleep(settings.scan_interval_seconds)


if __name__ == "__main__":
    asyncio.run(run_forever())
