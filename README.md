# Cross-Venue Prediction Market Scanner

A production-oriented Python bot that continuously scans **Polymarket** and **Kalshi** for identical or near-identical event contracts, compares settlement rules conservatively, and flags actionable arbitrage or mispricing opportunities **without placing trades**.

## Architecture Summary

The system is intentionally layered so venue-specific data collection, normalization, semantic rule comparison, pricing analysis, and alerting remain isolated.

### Pipeline

1. **Ingestion**
   - Pulls active/open markets from public REST APIs.
   - Supports websocket subscriptions with polling fallback.
   - Maintains normalized snapshots in SQLite.
2. **Normalization**
   - Converts Polymarket and Kalshi payloads into a shared `NormalizedMarket` schema.
   - Deterministically extracts thresholds, dates, sources, operators, and timezone hints.
3. **Candidate generation**
   - Filters by category, date proximity, and binary structure.
   - Scores title, subject, and rule similarity using RapidFuzz.
4. **Settlement comparison**
   - Applies deterministic risk checks first.
   - Uses an LLM only as a secondary adjudicator when enabled.
   - Caches LLM comparisons so repeated scans do not repeatedly spend tokens.
5. **Arbitrage engine**
   - Computes gross and net pricing edge after fees and slippage.
   - Produces liquidity-adjusted opportunity scores.
6. **Alerting**
   - Emits only high-confidence, sufficiently liquid opportunities.
   - Prints human-readable and JSON payloads.
   - Supports webhook fan-out.

### Decision policy

The bot classifies pairs into:
- `locked_in_arbitrage`
- `near_arbitrage`
- `directional_dislocation`
- `ignore`

It suppresses alerts when:
- equivalence confidence is below threshold,
- settlement ambiguity remains high,
- net edge is too small after costs,
- or liquidity is insufficient.

## Assumptions

- Public Polymarket market discovery uses the Gamma API and public CLOB order book endpoint.
- Public Kalshi discovery uses the v2 trade API market endpoints.
- Websocket schemas can drift; clients therefore degrade gracefully to polling.
- The default repository implementation uses SQLite for portability.
- Exchange fee models are configurable because public fee schedules and account-level treatments can vary.
- LLM calls use an OpenAI-compatible `chat/completions` interface with strict JSON output.

## Dependencies

- Python 3.10+ standard library (`asyncio`, `sqlite3`, `urllib`, `logging`, `dataclasses`, `json`)
- `pytest` for the test suite

Optional production upgrades the architecture was designed to accommodate later:
- `httpx` or `aiohttp` for richer async HTTP handling
- `websockets` for full streaming support
- `pydantic` for stricter runtime validation
- `rapidfuzz` or embedding libraries for higher-quality matching
- `aiosqlite` or Postgres drivers for heavier persistence workloads

Install with:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Folder Tree

```text
.
├── .env.example
├── README.md
├── requirements.txt
├── fixtures/
│   └── snapshots/
│       ├── kalshi_markets.json
│       └── polymarket_markets.json
├── src/
│   ├── alerts/
│   │   ├── dispatcher.py
│   │   └── formatter.py
│   ├── clients/
│   │   ├── kalshi_client.py
│   │   ├── llm_client.py
│   │   └── polymarket_client.py
│   ├── config/
│   │   └── settings.py
│   ├── main.py
│   ├── matching/
│   │   ├── candidate_generation.py
│   │   ├── llm_adjudicator.py
│   │   └── rule_similarity.py
│   ├── models/
│   │   └── schemas.py
│   ├── normalization/
│   │   ├── canonicalizer.py
│   │   └── parser.py
│   ├── pricing/
│   │   ├── arb_engine.py
│   │   ├── fees.py
│   │   └── slippage.py
│   └── storage/
│       └── repository.py
└── tests/
    ├── test_arb_engine.py
    ├── test_candidate_generation.py
    ├── test_llm_adjudicator_cache.py
    ├── test_parser.py
    └── test_scan_once.py
```

## Configuration

Copy `.env.example` to `.env` and tune thresholds.

Key variables:

- `SIMULATION_MODE=true|false`
- `ENABLE_LLM=true|false`
- `OPENAI_API_KEY=...`
- `MIN_EQUIVALENCE_CONFIDENCE=0.82`
- `MIN_NET_EDGE_BPS=40`
- `MIN_LIQUIDITY_SCORE=0.2`
- `DATABASE_URL=sqlite+aiosqlite:///./data/market_scanner.db`

## LLM Prompt Template

The exact prompt template used by the bot is defined in `src/matching/llm_adjudicator.py`.

```text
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
{
  "identical": boolean,
  "similarity_class": "identical" | "economically_equivalent_with_small_basis_risk" | "ambiguous" | "different",
  "confidence": number,
  "key_differences": [string],
  "hidden_risk_flags": [string],
  "normalized_market_a": {
    "subject": string,
    "metric": string,
    "operator": string,
    "threshold": string,
    "measurement_window": string,
    "cutoff_time": string,
    "timezone": string,
    "resolution_source": string,
    "special_conditions": [string]
  },
  "normalized_market_b": {
    "subject": string,
    "metric": string,
    "operator": string,
    "threshold": string,
    "measurement_window": string,
    "cutoff_time": string,
    "timezone": string,
    "resolution_source": string,
    "special_conditions": [string]
  },
  "short_explanation": string
}

Be conservative. If uncertain, set similarity_class to "ambiguous", identical=false, and explain the risk.
Highlight hidden basis risk such as first-print vs revised-print, local time vs UTC, official source mismatch,
and threshold-boundary differences like >50.0 vs >=50.0.
```

### Second-stage suppression policy

If:
- `similarity_class == ambiguous`, or
- `confidence < MIN_EQUIVALENCE_CONFIDENCE`

then the bot suppresses the actionable arbitrage alert and marks the pair as requiring manual review.

## Running the Bot

### Simulation mode

Uses snapshot files in `fixtures/snapshots/` and does not require external API calls.

```bash
PYTHONPATH=. python -m src.main
```

### One-off programmatic scan

```python
import asyncio
from src.main import scan_once

alerts = asyncio.run(scan_once())
print(alerts)
```

### Live mode

Set:

```bash
export SIMULATION_MODE=false
export ENABLE_LLM=true
export OPENAI_API_KEY=your_key_here
PYTHONPATH=. python -m src.main
```

## Testing

```bash
PYTHONPATH=. pytest -q
```

## Example Alerts

### Example 1: strong equivalence, positive net edge

```text
[locked_in_arbitrage] Will the Fed cut rates by June 30, 2026? <-> Fed cuts rates by June 2026?
Pair: polymarket:poly-fed-1 vs kalshi:FEDCUT-JUN26
Net edge: 509.0 bps | Profit per $100: $5.09
Confidence: 0.94 | Liquidity score: 1.00 | Opportunity score: 478.46
Rule summary: Same official source, same deadline, same yes orientation.
Risk flags: none
Manual review: no
URLs: https://polymarket.com/event/fed-cut-june-2026 | https://kalshi.com/markets/FEDCUT-JUN26
```

### Example 2: ambiguous basis risk, suppressed

```json
{
  "classification": "directional_dislocation",
  "requires_manual_review": true,
  "reason_codes": [
    "ambiguous",
    "first_release_vs_revised_print"
  ],
  "explanation": "Both contracts reference July 2026 CPI, but one resolves on first release while the other uses revised data. Alert suppressed pending manual review."
}
```

## Extending the System

### Add a new venue

1. Create a new client under `src/clients/`.
2. Add a normalization adapter in `src/normalization/canonicalizer.py` or a new dedicated module.
3. Extend `Venue` in `src/models/schemas.py`.
4. Feed the new normalized markets into the candidate generator.

### Improve matching quality

- Swap RapidFuzz for embedding-based nearest-neighbor search.
- Add domain-specific extractors for elections, sports, macro, and crypto.
- Build a complement matcher for YES-on-one equals NO-on-the-other cases.

### Improve pricing realism

- Replace heuristic slippage with full depth simulation.
- Add venue-specific fee curves and settlement fees.
- Add borrow/capital usage constraints for more realistic sizing.

### Operational hardening

- Add Postgres support.
- Add Prometheus metrics and health endpoints.
- Add dead-letter queues for malformed exchange payloads.
- Add alert deduplication windows and operator acknowledgements.

## Notes on Production Readiness

The code is production-oriented in structure, validation, retries, configuration, and conservative suppression logic, but you should still validate live endpoint details and venue-specific websocket schemas in your deployment environment before relying on unattended monitoring.
