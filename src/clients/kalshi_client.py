from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.config.settings import Settings
from src.models.schemas import StreamUpdate, Venue


class KalshiClient:
    """Client for Kalshi public REST market data."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def aclose(self) -> None:
        return None

    async def fetch_active_markets(self) -> list[dict[str, Any]]:
        params = urlencode({"status": "open", "limit": 1000})
        data = await _fetch_json(f"{self.settings.kalshi_api_base}/markets?{params}")
        return data.get("markets", data.get("events", []))

    async def fetch_market_detail(self, ticker: str) -> dict[str, Any]:
        data = await _fetch_json(f"{self.settings.kalshi_api_base}/markets/{ticker}")
        return data.get("market", data)

    async def fetch_orderbook(self, ticker: str) -> dict[str, Any]:
        return await _fetch_json(f"{self.settings.kalshi_api_base}/markets/{ticker}/orderbook")

    async def stream_updates(self, market_tickers: list[str]) -> AsyncIterator[StreamUpdate]:
        while False:
            yield
        for ticker in market_tickers:
            try:
                detail = await self.fetch_market_detail(ticker)
                yield StreamUpdate(
                    venue=Venue.KALSHI,
                    market_id=ticker,
                    best_bid=_cents_to_prob(detail.get("yes_bid") or detail.get("yes_bid_price")),
                    best_ask=_cents_to_prob(detail.get("yes_ask") or detail.get("yes_ask_price")),
                    last_trade=_cents_to_prob(detail.get("last_price") or detail.get("last_trade_price")),
                )
            except Exception:
                continue
            await asyncio.sleep(0)


def _cents_to_prob(value: Any) -> float | None:
    try:
        if value is None:
            return None
        value = float(value)
        return round(value / 100.0 if value > 1 else value, 4)
    except (TypeError, ValueError):
        return None


async def _fetch_json(url: str) -> Any:
    def _request() -> Any:
        request = Request(url, headers={"User-Agent": "PMBot/1.0"})
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))

    return await asyncio.to_thread(_request)
