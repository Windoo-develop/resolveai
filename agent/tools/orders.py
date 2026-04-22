"""Mock order tools."""

from __future__ import annotations

from typing import Any

from resolveai.agent.tools.registry import FAKE_ORDERS, mock_delay, tool


@tool
async def get_order_status(order_id: str) -> dict[str, Any]:
    """Get the status for a specific order."""

    await mock_delay()
    order = FAKE_ORDERS.get(order_id)
    if not order:
        return {"success": False, "error": f"Order {order_id} not found."}
    return {"success": True, **order}


@tool
async def get_customer_orders(customer_id: str, limit: int = 5) -> dict[str, Any]:
    """Return the customer's most recent orders."""

    await mock_delay()
    orders = [order for order in FAKE_ORDERS.values() if order["customer_id"] == customer_id]
    orders.sort(key=lambda item: item["created_at"], reverse=True)
    return {"success": True, "customer_id": customer_id, "orders": orders[:limit], "count": min(len(orders), limit)}


@tool
async def reschedule_delivery(order_id: str, new_date: str) -> dict[str, Any]:
    """Update the estimated delivery date for an order."""

    await mock_delay()
    order = FAKE_ORDERS.get(order_id)
    if not order:
        return {"success": False, "error": f"Order {order_id} not found."}
    if order["status"] in {"delivered", "cancelled", "returned"}:
        return {
            "success": False,
            "order_id": order_id,
            "error": f"Order in status '{order['status']}' cannot be rescheduled.",
        }

    old_date = order["estimated_delivery"]
    order["estimated_delivery"] = new_date
    return {
        "success": True,
        "order_id": order_id,
        "old_estimated_delivery": old_date,
        "estimated_delivery": new_date,
    }

