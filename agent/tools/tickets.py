"""Mock ticketing tools."""

from __future__ import annotations

from typing import Any

from resolveai.agent.tools.registry import FAKE_TICKETS, mock_delay, tool


@tool
async def create_ticket(
    customer_id: str,
    category: str,
    description: str,
    priority: str,
) -> dict[str, Any]:
    """Create a support ticket."""

    await mock_delay()
    next_index = len(FAKE_TICKETS) + 1
    ticket_id = f"T{next_index:03d}"
    ticket = {
        "ticket_id": ticket_id,
        "customer_id": customer_id,
        "category": category,
        "description": description,
        "priority": priority,
        "status": "open",
        "assigned_to": "Unassigned",
        "last_update": "2026-04-22T09:00:00Z",
        "url": f"https://resolveai.local/tickets/{ticket_id}",
    }
    FAKE_TICKETS[ticket_id] = ticket
    return {"success": True, **ticket}


@tool
async def get_ticket_status(ticket_id: str) -> dict[str, Any]:
    """Get ticket status by ID."""

    await mock_delay()
    ticket = FAKE_TICKETS.get(ticket_id)
    if not ticket:
        return {"success": False, "error": f"Ticket {ticket_id} not found."}
    return {"success": True, "ticket_id": ticket_id, "status": ticket["status"], "assigned_to": ticket["assigned_to"], "last_update": ticket["last_update"]}


@tool
async def escalate_to_human(session_id: str, reason: str, context_summary: str) -> dict[str, Any]:
    """Escalate the current support session to a human operator."""

    await mock_delay()
    operator_suffix = int("".join(filter(str.isdigit, session_id)) or "7") % 5 + 1
    return {
        "success": True,
        "session_id": session_id,
        "reason": reason,
        "context_summary": context_summary,
        "operator_id": f"OP-{operator_suffix:03d}",
        "eta_minutes": 12 + operator_suffix,
    }

