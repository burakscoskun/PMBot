from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable

from src.models.schemas import ParsedRuleFields

DATE_PATTERNS = [
    re.compile(r"\b(?:by|before|on|after)\s+([A-Z][a-z]{2,9}\s+\d{1,2},\s+\d{4})", re.IGNORECASE),
    re.compile(r"\b([A-Z][a-z]{2,9}\s+\d{1,2},\s+\d{4})", re.IGNORECASE),
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
]
THRESHOLD_PATTERN = re.compile(r"(?P<operator>>=|<=|>|<|at least|at most|over|under|above|below|equal to)\s*\$?(?P<threshold>\d+(?:\.\d+)?)\s*(?P<unit>%|percent|pts|points|bbl|usd|dollars)?", re.IGNORECASE)
TIMEZONE_PATTERN = re.compile(r"\b(UTC|ET|EST|EDT|CT|CST|CDT|PT|PST|PDT|local time)\b", re.IGNORECASE)
SOURCE_PATTERN = re.compile(r"\bsource:\s*([^.;]+)|\b(?:according to|as reported by|officially published by)\s+([^.;]+)", re.IGNORECASE)
ENTITY_PATTERN = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+|[A-Z]{2,})\b")
BOUNDARY_PATTERN = re.compile(r"\b(by|before|after|on|during|between)\b", re.IGNORECASE)
PERCENT_PATTERN = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|percent)\b", re.IGNORECASE)

OPERATOR_MAP = {
    "at least": ">=",
    "over": ">",
    "above": ">",
    "under": "<",
    "below": "<",
    "at most": "<=",
    "equal to": "==",
}


def _extract_date(text: str) -> datetime | None:
    for pattern in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        value = match.group(1)
        for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
    return None


def _normalize_operator(raw_operator: str | None) -> str | None:
    if not raw_operator:
        return None
    raw_operator = raw_operator.strip().lower()
    return OPERATOR_MAP.get(raw_operator, raw_operator)


def _collect_unique(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item and item not in seen:
            ordered.append(item)
            seen.add(item)
    return ordered


class RuleParser:
    """Deterministically extracts structured rule fields from market text."""

    def parse(self, title: str, description: str | None, raw_rules: str | None) -> ParsedRuleFields:
        combined = "\n".join(part for part in [title, description or "", raw_rules or ""] if part)
        lower = combined.lower()

        threshold_match = THRESHOLD_PATTERN.search(combined)
        source_match = SOURCE_PATTERN.search(combined)
        timezone_match = TIMEZONE_PATTERN.search(combined)
        boundary_match = BOUNDARY_PATTERN.search(combined)
        event_date = _extract_date(combined)

        metric = None
        if "inflation" in lower:
            metric = "inflation"
        elif "cpi" in lower:
            metric = "cpi"
        elif "price" in lower:
            metric = "price"
        elif "vote" in lower:
            metric = "vote"
        elif "confirm" in lower:
            metric = "confirmation"
        elif "rate" in lower:
            metric = "rates"

        subject = title.split("?")[0].strip()
        named_entities = _collect_unique(match.group(1) for match in ENTITY_PATTERN.finditer(combined))

        special_conditions: list[str] = []
        if "first release" in lower or "initial release" in lower or "first bls" in lower or "initial official" in lower:
            special_conditions.append("first_release")
        if "revised" in lower or "revision" in lower:
            special_conditions.append("revision_sensitive")
        if "void" in lower or "cancel" in lower:
            special_conditions.append("void_clause")
        if "official" in lower:
            special_conditions.append("official_source_required")
        if "local time" in lower:
            special_conditions.append("local_timezone_reference")
        if PERCENT_PATTERN.search(combined):
            special_conditions.append("percentage_threshold_present")

        resolution_source = None
        if source_match:
            resolution_source = source_match.group(1) or source_match.group(2)
            if resolution_source:
                resolution_source = resolution_source.strip()

        return ParsedRuleFields(
            subject=subject,
            metric=metric,
            operator=_normalize_operator(threshold_match.group("operator") if threshold_match else None),
            threshold=threshold_match.group("threshold") if threshold_match else None,
            measurement_window=boundary_match.group(1).lower() if boundary_match else None,
            cutoff_time=event_date.isoformat() if event_date else None,
            timezone=timezone_match.group(1).upper() if timezone_match else None,
            resolution_source=resolution_source,
            special_conditions=special_conditions,
            named_entities=named_entities,
            event_date=event_date,
            boundary_type=boundary_match.group(1).lower() if boundary_match else None,
        )
