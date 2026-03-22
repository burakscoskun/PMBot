from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any, get_type_hints


class Venue(str, Enum):
    POLYMARKET = "polymarket"
    KALSHI = "kalshi"


class OutcomeType(str, Enum):
    BINARY = "binary"
    RANGE = "range"
    MULTI = "multi"


class SimilarityClass(str, Enum):
    IDENTICAL = "identical"
    ECONOMICALLY_EQUIVALENT = "economically_equivalent_with_small_basis_risk"
    AMBIGUOUS = "ambiguous"
    DIFFERENT = "different"


class OpportunityClassification(str, Enum):
    LOCKED_IN_ARBITRAGE = "locked_in_arbitrage"
    NEAR_ARBITRAGE = "near_arbitrage"
    DIRECTIONAL_DISLOCATION = "directional_dislocation"
    IGNORE = "ignore"


@dataclass(slots=True)
class BaseSchema:
    def model_dump(self) -> dict[str, Any]:
        return _convert(asdict(self))

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(), default=_json_default)

    @classmethod
    def model_validate(cls, data: dict[str, Any]):
        return _coerce_dataclass(cls, data)

    @classmethod
    def model_validate_json(cls, data: str):
        return cls.model_validate(json.loads(data))


@dataclass(slots=True)
class BookLevel(BaseSchema):
    price: float
    size: float


@dataclass(slots=True)
class OrderBook(BaseSchema):
    bids: list[BookLevel] = field(default_factory=list)
    asks: list[BookLevel] = field(default_factory=list)


@dataclass(slots=True)
class ParsedRuleFields(BaseSchema):
    subject: str | None = None
    metric: str | None = None
    operator: str | None = None
    threshold: str | None = None
    measurement_window: str | None = None
    cutoff_time: str | None = None
    timezone: str | None = None
    resolution_source: str | None = None
    special_conditions: list[str] = field(default_factory=list)
    named_entities: list[str] = field(default_factory=list)
    event_date: datetime | None = None
    boundary_type: str | None = None


@dataclass(slots=True)
class NormalizedMarket(BaseSchema):
    venue: Venue
    market_id: str
    event_group: str | None = None
    series_ticker: str | None = None
    title: str = ""
    description: str | None = None
    raw_rules: str | None = None
    parsed_rules: ParsedRuleFields = field(default_factory=ParsedRuleFields)
    outcome_type: OutcomeType = OutcomeType.BINARY
    expiry_time: datetime | None = None
    resolution_time: datetime | None = None
    timezone: str | None = None
    category: str | None = None
    yes_bid: float | None = None
    yes_ask: float | None = None
    yes_mid: float | None = None
    no_bid: float | None = None
    no_ask: float | None = None
    last_trade: float | None = None
    liquidity: float | None = None
    volume_24h: float | None = None
    open_interest: float | None = None
    fee_bps: float = 0.0
    orderbook_depth: OrderBook = field(default_factory=OrderBook)
    url: str | None = None
    source_payload: dict[str, Any] = field(default_factory=dict)
    status: str = "open"


@dataclass(slots=True)
class MatchFeatures(BaseSchema):
    category_match: bool = False
    date_distance_hours: float | None = None
    subject_similarity: float = 0.0
    title_similarity: float = 0.0
    rule_similarity: float = 0.0
    threshold_match: bool = False
    operator_match: bool = False
    timezone_match: bool = False
    resolution_source_match: bool = False
    orientation_same: bool = True


@dataclass(slots=True)
class CandidateMatch(BaseSchema):
    market_a: NormalizedMarket
    market_b: NormalizedMarket
    features: MatchFeatures
    deterministic_score: float
    semantic_score: float = 0.0
    combined_score: float = 0.0
    rationale: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LLMComparisonResult(BaseSchema):
    identical: bool
    similarity_class: SimilarityClass
    confidence: float
    key_differences: list[str] = field(default_factory=list)
    hidden_risk_flags: list[str] = field(default_factory=list)
    normalized_market_a: ParsedRuleFields = field(default_factory=ParsedRuleFields)
    normalized_market_b: ParsedRuleFields = field(default_factory=ParsedRuleFields)
    short_explanation: str = ""


@dataclass(slots=True)
class CostEstimate(BaseSchema):
    fee_bps: float
    slippage_bps: float
    gross_edge_bps: float
    net_edge_bps: float
    executable_notional: float
    expected_profit_per_100: float


@dataclass(slots=True)
class Opportunity(BaseSchema):
    pair_key: str
    market_a: NormalizedMarket
    market_b: NormalizedMarket
    llm_result: LLMComparisonResult | None
    classification: OpportunityClassification
    confidence: float
    liquidity_score: float
    opportunity_score: float
    cost_estimate: CostEstimate
    explanation: str
    reason_codes: list[str] = field(default_factory=list)
    requires_manual_review: bool = False
    pricing_snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AlertPayload(BaseSchema):
    message: str
    json_payload: dict[str, Any]
    severity: str


@dataclass(slots=True)
class StreamUpdate(BaseSchema):
    venue: Venue
    market_id: str
    best_bid: float | None = None
    best_ask: float | None = None
    last_trade: float | None = None
    orderbook_depth: OrderBook | None = None
    received_at: datetime = field(default_factory=datetime.utcnow)


def _convert(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_convert(v) for v in value]
    if isinstance(value, dict):
        return {k: _convert(v) for k, v in value.items()}
    return value


def _json_default(value: Any) -> Any:
    return _convert(value)


def _coerce_dataclass(cls, data: dict[str, Any]):
    kwargs = {}
    annotations = get_type_hints(cls)
    for name, annotation in annotations.items():
        value = data.get(name)
        if annotation is datetime | None and isinstance(value, str):
            value = datetime.fromisoformat(value)
        elif annotation in (Venue, OutcomeType, SimilarityClass, OpportunityClassification) and isinstance(value, str):
            value = annotation(value)
        elif annotation is ParsedRuleFields and isinstance(value, dict):
            value = ParsedRuleFields.model_validate(value)
        elif annotation is OrderBook and isinstance(value, dict):
            value = OrderBook.model_validate(value)
        elif annotation is NormalizedMarket and isinstance(value, dict):
            value = NormalizedMarket.model_validate(value)
        elif annotation is MatchFeatures and isinstance(value, dict):
            value = MatchFeatures.model_validate(value)
        elif annotation is CostEstimate and isinstance(value, dict):
            value = CostEstimate.model_validate(value)
        elif annotation is LLMComparisonResult and isinstance(value, dict):
            value = LLMComparisonResult.model_validate(value)
        elif annotation == list[BookLevel] and isinstance(value, list):
            value = [BookLevel.model_validate(v) if isinstance(v, dict) else v for v in value]
        kwargs[name] = value
    return cls(**kwargs)
