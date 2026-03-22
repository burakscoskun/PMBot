from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.schemas import NormalizedMarket, OutcomeType, ParsedRuleFields, Venue
from src.normalization.parser import RuleParser


class MarketCanonicalizer:
    """Venue-specific payload normalization into the common market schema."""

    def __init__(self, rule_parser: RuleParser | None = None) -> None:
        self.rule_parser = rule_parser or RuleParser()

    def normalize_polymarket(self, payload: dict[str, Any], orderbook: dict[str, Any] | None = None) -> NormalizedMarket:
        title = payload.get("question") or payload.get("title") or payload.get("slug") or "Untitled"
        description = payload.get("description") or payload.get("subtitle")
        raw_rules = payload.get("rules") or payload.get("resolution_criteria") or payload.get("description")
        parsed_rules = self.rule_parser.parse(title, description, raw_rules)

        yes_bid = _to_float(payload.get("bestBid") or payload.get("best_bid"))
        yes_ask = _to_float(payload.get("bestAsk") or payload.get("best_ask"))
        yes_mid = _mid(yes_bid, yes_ask, payload.get("midpoint"))

        return NormalizedMarket(
            venue=Venue.POLYMARKET,
            market_id=str(payload.get("id") or payload.get("conditionId") or payload.get("slug")),
            event_group=payload.get("eventSlug") or payload.get("seriesSlug"),
            series_ticker=payload.get("slug"),
            title=title,
            description=description,
            raw_rules=raw_rules,
            parsed_rules=parsed_rules,
            outcome_type=_infer_outcome_type(payload.get("outcomes")),
            expiry_time=_to_datetime(payload.get("endDate") or payload.get("end_date_iso")),
            resolution_time=_to_datetime(payload.get("resolutionDate") or payload.get("resolution_date")),
            timezone=parsed_rules.timezone or payload.get("timezone") or "UTC",
            category=payload.get("category"),
            yes_bid=yes_bid,
            yes_ask=yes_ask,
            yes_mid=yes_mid,
            no_bid=_invert_price(yes_ask),
            no_ask=_invert_price(yes_bid),
            last_trade=_to_float(payload.get("lastTradePrice") or payload.get("last_trade_price")),
            liquidity=_to_float(payload.get("liquidity") or payload.get("liquidityNum")),
            volume_24h=_to_float(payload.get("volume24hr") or payload.get("volume24h") or payload.get("volume")),
            open_interest=_to_float(payload.get("openInterest")),
            orderbook_depth=_normalize_orderbook(orderbook),
            url=payload.get("url") or _polymarket_url(payload),
            source_payload=payload,
            status=payload.get("status") or ("open" if payload.get("active", True) else "closed"),
        )

    def normalize_kalshi(self, payload: dict[str, Any], orderbook: dict[str, Any] | None = None) -> NormalizedMarket:
        title = payload.get("title") or payload.get("subtitle") or payload.get("yes_sub_title") or payload.get("ticker")
        description = payload.get("rules_primary") or payload.get("rules_secondary") or payload.get("subtitle")
        raw_rules = payload.get("settlement_rules") or payload.get("rules_primary") or payload.get("result_description")
        parsed_rules = self.rule_parser.parse(title, description, raw_rules)

        yes_bid = cents_to_prob(payload.get("yes_bid") or payload.get("yes_bid_price"))
        yes_ask = cents_to_prob(payload.get("yes_ask") or payload.get("yes_ask_price"))
        yes_mid = _mid(yes_bid, yes_ask, payload.get("yes_mid"))

        return NormalizedMarket(
            venue=Venue.KALSHI,
            market_id=str(payload.get("ticker") or payload.get("market_id")),
            event_group=payload.get("event_ticker") or payload.get("series_ticker"),
            series_ticker=payload.get("series_ticker"),
            title=title,
            description=description,
            raw_rules=raw_rules,
            parsed_rules=parsed_rules,
            outcome_type=OutcomeType.BINARY,
            expiry_time=_to_datetime(payload.get("close_time") or payload.get("expiration_time")),
            resolution_time=_to_datetime(payload.get("settlement_time") or payload.get("expiration_time")),
            timezone=parsed_rules.timezone or payload.get("timezone") or "UTC",
            category=payload.get("category") or payload.get("market_type"),
            yes_bid=yes_bid,
            yes_ask=yes_ask,
            yes_mid=yes_mid,
            no_bid=cents_to_prob(payload.get("no_bid") or payload.get("no_bid_price")),
            no_ask=cents_to_prob(payload.get("no_ask") or payload.get("no_ask_price")),
            last_trade=cents_to_prob(payload.get("last_price") or payload.get("last_trade_price")),
            liquidity=_to_float(payload.get("liquidity") or payload.get("open_interest")),
            volume_24h=_to_float(payload.get("volume_24h") or payload.get("volume")),
            open_interest=_to_float(payload.get("open_interest")),
            orderbook_depth=_normalize_orderbook(orderbook, price_scale=100),
            url=payload.get("url") or _kalshi_url(payload),
            source_payload=payload,
            status=payload.get("status") or ("open" if payload.get("open", True) else "closed"),
        )


def _infer_outcome_type(outcomes: Any) -> OutcomeType:
    if not outcomes:
        return OutcomeType.BINARY
    if isinstance(outcomes, list) and len(outcomes) == 2:
        return OutcomeType.BINARY
    if isinstance(outcomes, list) and len(outcomes) > 2:
        return OutcomeType.MULTI
    return OutcomeType.BINARY


def _to_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _to_float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _mid(bid: float | None, ask: float | None, fallback: Any) -> float | None:
    if bid is not None and ask is not None:
        return round((bid + ask) / 2, 4)
    return _to_float(fallback)


def _invert_price(value: float | None) -> float | None:
    if value is None:
        return None
    return round(max(0.0, 1.0 - value), 4)


def cents_to_prob(value: Any) -> float | None:
    maybe = _to_float(value)
    if maybe is None:
        return None
    if maybe > 1:
        return round(maybe / 100.0, 4)
    return round(maybe, 4)


def _normalize_orderbook(orderbook: dict[str, Any] | None, price_scale: int = 1):
    from src.models.schemas import BookLevel, OrderBook

    if not orderbook:
        return OrderBook()
    bids = [BookLevel(price=round(float(level[0]) / price_scale, 4), size=float(level[1])) for level in orderbook.get("bids", [])]
    asks = [BookLevel(price=round(float(level[0]) / price_scale, 4), size=float(level[1])) for level in orderbook.get("asks", [])]
    return OrderBook(bids=bids, asks=asks)


def _polymarket_url(payload: dict[str, Any]) -> str | None:
    slug = payload.get("slug") or payload.get("market_slug")
    return f"https://polymarket.com/event/{slug}" if slug else None


def _kalshi_url(payload: dict[str, Any]) -> str | None:
    ticker = payload.get("ticker")
    return f"https://kalshi.com/markets/{ticker}" if ticker else None
