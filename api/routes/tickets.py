"""Ticket management routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from resolveai.db.models import Ticket
from resolveai.db.session import get_db_session

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("")
async def list_tickets(
    resolved: bool | None = None,
    escalated: bool | None = None,
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List tickets with basic filters."""

    statement = select(Ticket).order_by(Ticket.created_at.desc())
    if resolved is not None:
        statement = statement.where(Ticket.resolved == resolved)
    if escalated is not None:
        statement = statement.where(Ticket.escalated == escalated)
    if date_from is not None:
        statement = statement.where(Ticket.created_at >= date_from)
    if date_to is not None:
        statement = statement.where(Ticket.created_at <= date_to)

    result = await session.execute(statement)
    tickets = result.scalars().all()
    return [
        {
            "id": ticket.id,
            "session_id": ticket.session_id,
            "customer_id": ticket.customer_id,
            "channel": ticket.channel,
            "intent": ticket.intent,
            "confidence": ticket.confidence,
            "escalated": ticket.escalated,
            "resolved": ticket.resolved,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
            "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        }
        for ticket in tickets
    ]


@router.get("/{ticket_id}")
async def get_ticket(ticket_id: str, session: AsyncSession = Depends(get_db_session)) -> dict[str, Any]:
    """Return a ticket with its action logs."""

    statement = (
        select(Ticket)
        .options(selectinload(Ticket.action_logs))
        .where(Ticket.id == ticket_id)
    )
    result = await session.execute(statement)
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    return {
        "id": ticket.id,
        "session_id": ticket.session_id,
        "customer_id": ticket.customer_id,
        "channel": ticket.channel,
        "raw_message": ticket.raw_message,
        "intent": ticket.intent,
        "confidence": ticket.confidence,
        "actions_taken": ticket.actions_taken,
        "final_response": ticket.final_response,
        "escalated": ticket.escalated,
        "resolved": ticket.resolved,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "action_logs": [
            {
                "id": action.id,
                "tool_name": action.tool_name,
                "tool_input": action.tool_input,
                "tool_output": action.tool_output,
                "success": action.success,
                "duration_ms": action.duration_ms,
                "created_at": action.created_at.isoformat() if action.created_at else None,
            }
            for action in sorted(ticket.action_logs, key=lambda item: item.created_at or datetime.min.replace(tzinfo=UTC))
        ],
    }


@router.patch("/{ticket_id}/resolve")
async def resolve_ticket(ticket_id: str, session: AsyncSession = Depends(get_db_session)) -> dict[str, Any]:
    """Mark a ticket as resolved."""

    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    ticket.resolved = True
    ticket.resolved_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(ticket)
    return {
        "id": ticket.id,
        "resolved": ticket.resolved,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
    }

