from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.config.settings import Settings
from src.models.schemas import StreamUpdate, Venue


class PolymarketClient:
    """Client for Polymarket public market data APIs.

    Websocket streaming is intentionally stubbed to polling because the standard library environment used by
    this project may not have websocket dependencies installed. The adapter remains isolated so a richer
    implementation can be swapped in later without changing the rest of the system.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def aclose(self) -> None:
        return None

    async def fetch_active_markets(self) -> list[dict[str, Any]]:
        params = urlencode({"active": "true", "closed": "false", "limit": 500})
        data = await _fetch_json(f"{self.settings.polymarket_api_base}/markets?{params}")
        return data if isinstance(data, list) else data.get("markets", [])

    async def fetch_market_detail(self, market_id: str) -> dict[str, Any]:
        return await _fetch_json(f"{self.settings.polymarket_api_base}/markets/{market_id}")

    async def fetch_orderbook(self, token_id: str) -> dict[str, Any]:
        params = urlencode({"token_id": token_id})
        return await _fetch_json(f"{self.settings.polymarket_clob_base}/book?{params}")

    async def stream_updates(self, market_ids: list[str]) -> AsyncIterator[StreamUpdate]:
        while False:
            yield
        for market_id in market_ids:
            try:
                detail = await self.fetch_market_detail(market_id)
                yield StreamUpdate(
                    venue=Venue.POLYMARKET,
                    market_id=market_id,
                    best_bid=_safe_float(detail.get("bestBid") or detail.get("best_bid")),
                    best_ask=_safe_float(detail.get("bestAsk") or detail.get("best_ask")),
                    last_trade=_safe_float(detail.get("lastTradePrice") or detail.get("last_trade_price")),
                )
            except Exception:
                continue
            await asyncio.sleep(0)


def _safe_float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


async def _fetch_json(url: str) -> Any:
    def _request() -> Any:
        request = Request(url, headers={"User-Agent": "PMBot/1.0"})
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))

    return await asyncio.to_thread(_request)
