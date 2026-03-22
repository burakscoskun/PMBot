from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.models.schemas import LLMComparisonResult, NormalizedMarket, Opportunity


class Repository:
    """SQLite-backed persistence for normalized markets, rule comparisons, and opportunities."""

    def __init__(self, database_url: str) -> None:
        if database_url.startswith("sqlite+aiosqlite:///"):
            self.path = Path(database_url.replace("sqlite+aiosqlite:///", "", 1))
        elif database_url.startswith("sqlite:///"):
            self.path = Path(database_url.replace("sqlite:///", "", 1))
        else:
            raise ValueError("Only sqlite database URLs are supported by the default repository")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    async def initialize(self) -> None:
        def _init() -> None:
            with sqlite3.connect(self.path) as db:
                db.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS normalized_markets (
                        venue TEXT NOT NULL,
                        market_id TEXT NOT NULL,
                        payload TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (venue, market_id)
                    );
                    CREATE TABLE IF NOT EXISTS rule_comparisons (
                        pair_key TEXT PRIMARY KEY,
                        payload TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS opportunities (
                        pair_key TEXT PRIMARY KEY,
                        payload TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    """
                )
                db.commit()

        await asyncio.to_thread(_init)

    async def upsert_market(self, market: NormalizedMarket) -> None:
        await self._execute(
            """
            INSERT INTO normalized_markets (venue, market_id, payload, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(venue, market_id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at
            """,
            (market.venue.value, market.market_id, market.model_dump_json(), datetime.now(timezone.utc).isoformat()),
        )

    async def get_cached_rule_comparison(self, pair_key: str, max_age_seconds: int) -> LLMComparisonResult | None:
        row = await self._fetchone("SELECT payload, updated_at FROM rule_comparisons WHERE pair_key = ?", (pair_key,))
        if not row:
            return None
        payload, updated_at = row
        updated = datetime.fromisoformat(updated_at)
        if datetime.now(timezone.utc) - updated > timedelta(seconds=max_age_seconds):
            return None
        return LLMComparisonResult.model_validate_json(payload)

    async def cache_rule_comparison(self, pair_key: str, result: LLMComparisonResult) -> None:
        await self._execute(
            """
            INSERT INTO rule_comparisons (pair_key, payload, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(pair_key) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at
            """,
            (pair_key, result.model_dump_json(), datetime.now(timezone.utc).isoformat()),
        )

    async def store_opportunity(self, opportunity: Opportunity) -> None:
        await self._execute(
            """
            INSERT INTO opportunities (pair_key, payload, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(pair_key) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at
            """,
            (opportunity.pair_key, opportunity.model_dump_json(), datetime.now(timezone.utc).isoformat()),
        )

    async def export_opportunities(self) -> list[dict]:
        rows = await self._fetchall("SELECT payload FROM opportunities ORDER BY updated_at DESC", ())
        return [json.loads(row[0]) for row in rows]

    async def _execute(self, query: str, params: tuple) -> None:
        def _run() -> None:
            with sqlite3.connect(self.path) as db:
                db.execute(query, params)
                db.commit()

        await asyncio.to_thread(_run)

    async def _fetchone(self, query: str, params: tuple):
        def _run():
            with sqlite3.connect(self.path) as db:
                return db.execute(query, params).fetchone()

        return await asyncio.to_thread(_run)

    async def _fetchall(self, query: str, params: tuple):
        def _run():
            with sqlite3.connect(self.path) as db:
                return db.execute(query, params).fetchall()

        return await asyncio.to_thread(_run)
