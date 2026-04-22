"""pgvector-backed long-term memory."""

from __future__ import annotations

import hashlib
from typing import Any

import structlog
from sqlalchemy import select

from resolveai.db.models import CustomerMemory
from resolveai.db.session import session_scope

logger = structlog.get_logger()

_memory: "LongTermMemory | None" = None


class LongTermMemory:
    """Persist and retrieve semantic customer memories."""

    async def save_interaction(self, customer_id: str, ticket: dict[str, Any], result: str) -> None:
        summary = (
            f"Intent={ticket.get('intent')} "
            f"Escalated={ticket.get('escalated')} "
            f"Resolved={ticket.get('resolved')} "
            f"Customer said: {ticket.get('raw_message', '')[:220]} "
            f"Response: {result[:220]}"
        )
        embedding = await self.generate_embedding(summary)

        async with session_scope() as session:
            session.add(
                CustomerMemory(
                    customer_id=customer_id,
                    summary=summary,
                    embedding=embedding,
                )
            )
        logger.info("memory.long_term.saved", customer_id=customer_id)

    async def get_customer_history(self, customer_id: str, limit: int = 10) -> list[dict[str, Any]]:
        async with session_scope() as session:
            statement = (
                select(CustomerMemory)
                .where(CustomerMemory.customer_id == customer_id)
                .order_by(CustomerMemory.updated_at.desc())
                .limit(limit)
            )
            result = await session.execute(statement)
            rows = result.scalars().all()
        return [
            {
                "id": row.id,
                "customer_id": row.customer_id,
                "summary": row.summary,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                "resolved": "Resolved=True" in row.summary,
            }
            for row in rows
        ]

    async def search_similar_cases(self, query_embedding: list[float], limit: int = 5) -> list[CustomerMemory]:
        async with session_scope() as session:
            statement = (
                select(CustomerMemory)
                .order_by(CustomerMemory.embedding.cosine_distance(query_embedding))
                .limit(limit)
            )
            result = await session.execute(statement)
            return list(result.scalars().all())

    async def generate_embedding(self, text: str) -> list[float]:
        """Generate a deterministic 1536-d embedding placeholder.

        Anthropic's official docs currently state that the platform does not provide
        a native embedding model. This adapter keeps pgvector search operational while
        preserving a single method boundary for swapping in a provider-backed embedder.
        """

        digest = hashlib.sha512(text.encode("utf-8")).digest()
        seed = hashlib.blake2b(text.encode("utf-8"), digest_size=64).digest()
        vector: list[float] = []
        for index in range(1536):
            left = digest[index % len(digest)]
            right = seed[(index * 7) % len(seed)]
            mixed = ((left << 1) ^ right ^ index) & 0xFF
            vector.append((mixed / 127.5) - 1.0)
        return vector


def get_long_term_memory() -> LongTermMemory:
    """Return a shared long-term memory instance."""

    global _memory
    if _memory is None:
        _memory = LongTermMemory()
    return _memory

