"""Redis-backed short-term session memory."""

from __future__ import annotations

import json
from typing import Any, cast

import redis.asyncio as redis
import structlog

from resolveai.agent.state import AgentState
from resolveai.config import get_settings

logger = structlog.get_logger()

_memory: "ShortTermMemory | None" = None


class ShortTermMemory:
    """Store serialized conversation state in Redis."""

    def __init__(self) -> None:
        settings = get_settings()
        self.ttl_seconds = settings.session_ttl_seconds
        self.client = redis.from_url(settings.redis_url, decode_responses=True)

    async def save_session(self, session_id: str, state: AgentState) -> None:
        await self.client.set(self._key(session_id), json.dumps(state, default=str), ex=self.ttl_seconds)
        logger.info("memory.short_term.saved", session_id=session_id)

    async def get_session(self, session_id: str) -> AgentState | None:
        raw_value = await self.client.get(self._key(session_id))
        if raw_value is None:
            return None
        return cast(AgentState, json.loads(raw_value))

    async def update_session(self, session_id: str, updates: dict[str, Any]) -> None:
        existing = await self.get_session(session_id)
        if existing is None:
            return
        existing.update(updates)
        await self.save_session(session_id, existing)
        logger.info("memory.short_term.updated", session_id=session_id, updated_fields=sorted(updates))

    async def delete_session(self, session_id: str) -> None:
        await self.client.delete(self._key(session_id))
        logger.info("memory.short_term.deleted", session_id=session_id)

    async def close(self) -> None:
        await self.client.aclose()
        logger.info("memory.short_term.closed")

    def _key(self, session_id: str) -> str:
        return f"resolveai:session:{session_id}"


def get_short_term_memory() -> ShortTermMemory:
    """Return a shared short-term memory instance."""

    global _memory
    if _memory is None:
        _memory = ShortTermMemory()
    return _memory

