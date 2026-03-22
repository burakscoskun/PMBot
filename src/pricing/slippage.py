from __future__ import annotations

from src.config.settings import Settings
from src.models.schemas import NormalizedMarket


class SlippageModel:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def estimate_bps(self, market: NormalizedMarket, target_notional: float = 100.0) -> float:
        depth = market.orderbook_depth.asks if market.orderbook_depth.asks else market.orderbook_depth.bids
        if not depth:
            return self.settings.default_slippage_bps * 2
        cumulative = 0.0
        weighted = 0.0
        for level in depth:
            cumulative += level.size
            weighted += level.price * level.size
            if cumulative >= target_notional:
                break
        if cumulative <= 0:
            return self.settings.default_slippage_bps * 2
        avg_price = weighted / cumulative
        reference = market.yes_mid or market.yes_ask or market.yes_bid or 0.5
        return abs(avg_price - reference) * 10000

    def liquidity_score(self, market_a: NormalizedMarket, market_b: NormalizedMarket) -> float:
        liquidity = min(market_a.liquidity or 0.0, market_b.liquidity or 0.0)
        if liquidity <= 0:
            return 0.0
        return min(liquidity / 5000.0, 1.0)
