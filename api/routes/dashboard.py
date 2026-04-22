"""Analytics endpoints."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from statistics import mean
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from resolveai.db.models import Ticket
from resolveai.db.session import get_db_session

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats")
async def dashboard_stats(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Return operational dashboard statistics."""

    statement = select(Ticket)
    if date_from is not None:
        statement = statement.where(Ticket.created_at >= date_from)
    if date_to is not None:
        statement = statement.where(Ticket.created_at <= date_to)

    result = await session.execute(statement)
    tickets = result.scalars().all()

    total_tickets = len(tickets)
    resolved_by_agent_count = sum(1 for ticket in tickets if ticket.resolved and not ticket.escalated)
    escalated_count = sum(1 for ticket in tickets if ticket.escalated)
    avg_confidence = mean([ticket.confidence for ticket in tickets]) if tickets else 0.0

    resolution_times = [
        (ticket.resolved_at - ticket.created_at).total_seconds()
        for ticket in tickets
        if ticket.resolved_at and ticket.created_at
    ]
    hourly_volume = [0] * 24
    for ticket in tickets:
        if ticket.created_at is not None:
            hourly_volume[ticket.created_at.hour] += 1

    top_5_intents = [
        {"intent": intent, "count": count}
        for intent, count in Counter(ticket.intent for ticket in tickets).most_common(5)
    ]

    return {
        "total_tickets": total_tickets,
        "resolved_by_agent": {
            "count": resolved_by_agent_count,
            "percentage": round((resolved_by_agent_count / total_tickets) * 100, 2) if total_tickets else 0.0,
        },
        "escalated": {
            "count": escalated_count,
            "percentage": round((escalated_count / total_tickets) * 100, 2) if total_tickets else 0.0,
        },
        "avg_confidence": round(avg_confidence, 4),
        "avg_resolution_time_seconds": round(mean(resolution_times), 2) if resolution_times else 0.0,
        "top_5_intents": top_5_intents,
        "hourly_volume": hourly_volume,
    }

