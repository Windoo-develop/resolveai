"""Mock billing tools."""

from __future__ import annotations

from typing import Any

from resolveai.agent.tools.registry import FAKE_ORDERS, FAKE_PAYMENTS, FAKE_SUBSCRIPTIONS, mock_delay, tool
from resolveai.config import get_settings


@tool
async def get_payment_history(customer_id: str, limit: int = 5) -> dict[str, Any]:
    """Return the latest payment history for a customer."""

    await mock_delay()
    payments = list(FAKE_PAYMENTS.get(customer_id, []))
    payments.sort(key=lambda item: item["paid_at"], reverse=True)
    return {"success": True, "customer_id": customer_id, "payments": payments[:limit], "count": min(len(payments), limit)}


@tool
async def process_refund(order_id: str, amount: float, reason: str) -> dict[str, Any]:
    """Process a refund within the configured autonomous limit."""

    await mock_delay()
    settings = get_settings()
    order = FAKE_ORDERS.get(order_id)
    if not order:
        return {"success": False, "error": f"Order {order_id} not found.", "status": "rejected"}

    if amount > settings.max_refund_autonomous:
        return {
            "success": False,
            "order_id": order_id,
            "amount": amount,
            "status": "rejected",
            "error": f"Refund amount exceeds autonomous limit of {settings.max_refund_autonomous:.2f} USD.",
        }

    refund_id = f"RFD-{order_id[-3:]}-{int(amount * 100)}"
    FAKE_PAYMENTS.setdefault(order["customer_id"], []).insert(
        0,
        {
            "payment_id": refund_id,
            "order_id": order_id,
            "amount": -round(amount, 2),
            "status": "refunded",
            "paid_at": "2026-04-22",
        },
    )
    return {
        "success": True,
        "refund_id": refund_id,
        "order_id": order_id,
        "amount": round(amount, 2),
        "reason": reason,
        "status": "processed",
    }


@tool
async def get_subscription_info(customer_id: str) -> dict[str, Any]:
    """Return subscription details for the customer."""

    await mock_delay()
    subscription = FAKE_SUBSCRIPTIONS.get(customer_id)
    if not subscription:
        return {"success": False, "error": f"Subscription for customer {customer_id} not found."}
    return {"success": True, "customer_id": customer_id, **subscription}


@tool
async def change_subscription(customer_id: str, new_plan: str) -> dict[str, Any]:
    """Change the customer's subscription plan."""

    await mock_delay()
    subscription = FAKE_SUBSCRIPTIONS.get(customer_id)
    if not subscription:
        return {"success": False, "error": f"Subscription for customer {customer_id} not found."}

    old_plan = subscription["plan"]
    subscription["plan"] = new_plan
    subscription["status"] = "active"
    return {
        "success": True,
        "customer_id": customer_id,
        "old_plan": old_plan,
        "new_plan": new_plan,
        "status": "active",
    }

