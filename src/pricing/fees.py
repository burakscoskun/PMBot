from __future__ import annotations

from src.config.settings import Settings
from src.models.schemas import NormalizedMarket, Venue


class FeeModel:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def estimate_bps(self, market: NormalizedMarket) -> float:
        if market.fee_bps:
            return market.fee_bps
        if market.venue == Venue.POLYMARKET:
            return self.settings.polymarket_fee_bps
        if market.venue == Venue.KALSHI:
            return self.settings.kalshi_fee_bps
        return 0.0
