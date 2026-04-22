"""Mock CRM tools."""

from __future__ import annotations

from typing import Any

from resolveai.agent.tools.registry import FAKE_CUSTOMER_NOTES, FAKE_CUSTOMERS, mock_delay, tool


@tool
async def get_customer_info(customer_id: str) -> dict[str, Any]:
    """Return customer profile details."""

    await mock_delay()
    customer = FAKE_CUSTOMERS.get(customer_id)
    if not customer:
        return {"success": False, "error": f"Customer {customer_id} not found."}
    return {"success": True, **customer, "notes": FAKE_CUSTOMER_NOTES.get(customer_id, [])}


@tool
async def update_customer_notes(customer_id: str, note: str) -> dict[str, Any]:
    """Append a note to the customer profile."""

    await mock_delay()
    if customer_id not in FAKE_CUSTOMERS:
        return {"success": False, "error": f"Customer {customer_id} not found."}

    notes = FAKE_CUSTOMER_NOTES.setdefault(customer_id, [])
    notes.append(note)
    return {"success": True, "customer_id": customer_id, "note": note, "notes_count": len(notes)}

