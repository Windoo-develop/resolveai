"""Tool registration and shared mock data."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog

logger = structlog.get_logger()

ToolCallable = Callable[..., Awaitable[dict[str, Any]]]


@dataclass(slots=True)
class RegisteredTool:
    """Metadata for a registered tool."""

    name: str
    handler: ToolCallable
    module: str


FAKE_CUSTOMERS: dict[str, dict[str, Any]] = {
    "C001": {
        "customer_id": "C001",
        "name": "Anna Petrova",
        "email": "anna.petrova@example.com",
        "tier": "gold",
        "since_date": "2021-03-14",
        "total_orders": 3,
        "total_spent": 438.20,
    },
    "C002": {
        "customer_id": "C002",
        "name": "Ivan Sokolov",
        "email": "ivan.sokolov@example.com",
        "tier": "silver",
        "since_date": "2022-07-09",
        "total_orders": 2,
        "total_spent": 182.45,
    },
    "C003": {
        "customer_id": "C003",
        "name": "Maria Kuznetsova",
        "email": "maria.kuznetsova@example.com",
        "tier": "platinum",
        "since_date": "2020-11-22",
        "total_orders": 2,
        "total_spent": 861.10,
    },
    "C004": {
        "customer_id": "C004",
        "name": "Dmitry Orlov",
        "email": "dmitry.orlov@example.com",
        "tier": "bronze",
        "since_date": "2024-01-18",
        "total_orders": 2,
        "total_spent": 124.99,
    },
    "C005": {
        "customer_id": "C005",
        "name": "Elena Volkova",
        "email": "elena.volkova@example.com",
        "tier": "silver",
        "since_date": "2023-05-03",
        "total_orders": 1,
        "total_spent": 74.50,
    },
}

FAKE_ORDERS: dict[str, dict[str, Any]] = {
    "O001": {
        "order_id": "O001",
        "customer_id": "C001",
        "status": "delivered",
        "created_at": "2026-04-02T10:15:00Z",
        "estimated_delivery": "2026-04-05",
        "tracking_number": "TRK-1001",
        "items": ["Resolve Mouse", "USB-C Cable"],
        "total_amount": 79.90,
    },
    "O002": {
        "order_id": "O002",
        "customer_id": "C001",
        "status": "in_transit",
        "created_at": "2026-04-18T12:00:00Z",
        "estimated_delivery": "2026-04-24",
        "tracking_number": "TRK-1002",
        "items": ["Resolve Headphones"],
        "total_amount": 129.00,
    },
    "O003": {
        "order_id": "O003",
        "customer_id": "C001",
        "status": "processing",
        "created_at": "2026-04-21T08:30:00Z",
        "estimated_delivery": "2026-04-27",
        "tracking_number": "TRK-1003",
        "items": ["Laptop Stand"],
        "total_amount": 49.30,
    },
    "O004": {
        "order_id": "O004",
        "customer_id": "C002",
        "status": "delivered",
        "created_at": "2026-03-29T09:45:00Z",
        "estimated_delivery": "2026-04-03",
        "tracking_number": "TRK-2001",
        "items": ["Wireless Charger"],
        "total_amount": 34.99,
    },
    "O005": {
        "order_id": "O005",
        "customer_id": "C002",
        "status": "returned",
        "created_at": "2026-04-10T14:20:00Z",
        "estimated_delivery": "2026-04-14",
        "tracking_number": "TRK-2002",
        "items": ["Bluetooth Speaker"],
        "total_amount": 147.46,
    },
    "O006": {
        "order_id": "O006",
        "customer_id": "C003",
        "status": "delivered",
        "created_at": "2026-03-15T16:00:00Z",
        "estimated_delivery": "2026-03-19",
        "tracking_number": "TRK-3001",
        "items": ["Standing Desk"],
        "total_amount": 329.00,
    },
    "O007": {
        "order_id": "O007",
        "customer_id": "C003",
        "status": "out_for_delivery",
        "created_at": "2026-04-19T11:40:00Z",
        "estimated_delivery": "2026-04-22",
        "tracking_number": "TRK-3002",
        "items": ["Mechanical Keyboard"],
        "total_amount": 119.00,
    },
    "O008": {
        "order_id": "O008",
        "customer_id": "C004",
        "status": "processing",
        "created_at": "2026-04-20T13:15:00Z",
        "estimated_delivery": "2026-04-28",
        "tracking_number": "TRK-4001",
        "items": ["4K Webcam"],
        "total_amount": 89.99,
    },
    "O009": {
        "order_id": "O009",
        "customer_id": "C004",
        "status": "cancelled",
        "created_at": "2026-04-08T07:00:00Z",
        "estimated_delivery": "2026-04-12",
        "tracking_number": "TRK-4002",
        "items": ["Desk Lamp"],
        "total_amount": 35.00,
    },
    "O010": {
        "order_id": "O010",
        "customer_id": "C005",
        "status": "delivered",
        "created_at": "2026-04-01T15:10:00Z",
        "estimated_delivery": "2026-04-04",
        "tracking_number": "TRK-5001",
        "items": ["Phone Case", "Screen Protector"],
        "total_amount": 74.50,
    },
}

FAKE_PAYMENTS: dict[str, list[dict[str, Any]]] = {
    "C001": [
        {"payment_id": "P001", "order_id": "O003", "amount": 49.30, "status": "captured", "paid_at": "2026-04-21"},
        {"payment_id": "P002", "order_id": "O002", "amount": 129.00, "status": "captured", "paid_at": "2026-04-18"},
        {"payment_id": "P003", "order_id": "O001", "amount": 79.90, "status": "captured", "paid_at": "2026-04-02"},
    ],
    "C002": [
        {"payment_id": "P004", "order_id": "O005", "amount": 147.46, "status": "captured", "paid_at": "2026-04-10"},
        {"payment_id": "P005", "order_id": "O004", "amount": 34.99, "status": "captured", "paid_at": "2026-03-29"},
    ],
    "C003": [
        {"payment_id": "P006", "order_id": "O007", "amount": 119.00, "status": "captured", "paid_at": "2026-04-19"},
        {"payment_id": "P007", "order_id": "O006", "amount": 329.00, "status": "captured", "paid_at": "2026-03-15"},
    ],
    "C004": [
        {"payment_id": "P008", "order_id": "O008", "amount": 89.99, "status": "authorized", "paid_at": "2026-04-20"},
        {"payment_id": "P009", "order_id": "O009", "amount": 35.00, "status": "refunded", "paid_at": "2026-04-08"},
    ],
    "C005": [
        {"payment_id": "P010", "order_id": "O010", "amount": 74.50, "status": "captured", "paid_at": "2026-04-01"},
    ],
}

FAKE_SUBSCRIPTIONS: dict[str, dict[str, Any]] = {
    "C001": {"plan": "business", "status": "active", "next_billing": "2026-05-01", "amount": 49.00},
    "C002": {"plan": "starter", "status": "active", "next_billing": "2026-05-09", "amount": 19.00},
    "C003": {"plan": "enterprise", "status": "active", "next_billing": "2026-05-22", "amount": 199.00},
    "C004": {"plan": "starter", "status": "past_due", "next_billing": "2026-04-25", "amount": 19.00},
    "C005": {"plan": "pro", "status": "trialing", "next_billing": "2026-05-03", "amount": 29.00},
}

FAKE_CUSTOMER_NOTES: dict[str, list[str]] = {
    "C001": ["Prefers Telegram support."],
    "C002": ["Asked about refund policy in January."],
    "C003": ["Priority enterprise account."],
    "C004": ["New customer, onboarding in progress."],
    "C005": ["Trial account, sensitive to billing changes."],
}

FAKE_TICKETS: dict[str, dict[str, Any]] = {
    "T001": {
        "ticket_id": "T001",
        "customer_id": "C002",
        "category": "REFUND",
        "description": "Refund investigation for returned speaker.",
        "priority": "medium",
        "status": "open",
        "assigned_to": "Olga Smirnova",
        "last_update": "2026-04-18T09:30:00Z",
        "url": "https://resolveai.local/tickets/T001",
    },
    "T002": {
        "ticket_id": "T002",
        "customer_id": "C004",
        "category": "TECHNICAL",
        "description": "Checkout error on web storefront.",
        "priority": "high",
        "status": "investigating",
        "assigned_to": "Sergey Volkov",
        "last_update": "2026-04-21T16:10:00Z",
        "url": "https://resolveai.local/tickets/T002",
    },
}

_REGISTERED_TOOLS: dict[str, RegisteredTool] = {}


def get_customer_name(customer_id: str) -> str:
    """Return a mock customer name."""

    return FAKE_CUSTOMERS.get(customer_id, {}).get("name", "Customer")


def tool(func: ToolCallable | None = None, *, name: str | None = None) -> Callable[..., ToolCallable] | ToolCallable:
    """Register a coroutine as an agent tool."""

    def decorator(handler: ToolCallable) -> ToolCallable:
        tool_name = name or handler.__name__
        _REGISTERED_TOOLS[tool_name] = RegisteredTool(
            name=tool_name,
            handler=handler,
            module=handler.__module__,
        )
        return handler

    if func is not None:
        return decorator(func)
    return decorator


async def mock_delay() -> None:
    """Add a realistic async delay to tool mocks."""

    await asyncio.sleep(random.uniform(0.1, 0.3))


class ToolRegistry:
    """Runtime registry for support tools."""

    def __init__(self) -> None:
        self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        if len(_REGISTERED_TOOLS) >= 12:
            return
        from resolveai.agent.tools import billing, crm, notifications, orders, tickets  # noqa: F401

    def list_tools(self) -> list[str]:
        return sorted(_REGISTERED_TOOLS)

    async def invoke(
        self,
        name: str,
        *,
        log_context: dict[str, Any] | None = None,
        **tool_kwargs: Any,
    ) -> dict[str, Any]:
        """Invoke a tool and normalize the result."""

        bound_logger = logger.bind(**(log_context or {}), tool_name=name)
        tool_spec = _REGISTERED_TOOLS.get(name)
        if tool_spec is None:
            bound_logger.error("tool.not_found", tool_name=name)
            return {
                "tool_name": name,
                "success": False,
                "error": f"Tool '{name}' is not registered.",
                "tool_input": tool_kwargs,
                "duration_ms": 0,
            }

        started = time.perf_counter()
        try:
            bound_logger.info("tool.started", tool_input=tool_kwargs)
            result = await tool_spec.handler(**tool_kwargs)
            duration_ms = int((time.perf_counter() - started) * 1000)
            normalized = {
                "tool_name": name,
                "tool_input": tool_kwargs,
                "duration_ms": duration_ms,
                **result,
            }
            bound_logger.info("tool.finished", success=normalized.get("success", False), duration_ms=duration_ms)
            return normalized
        except Exception as exc:  # pragma: no cover - safety net
            duration_ms = int((time.perf_counter() - started) * 1000)
            bound_logger.exception("tool.failed", error=str(exc), duration_ms=duration_ms)
            return {
                "tool_name": name,
                "tool_input": tool_kwargs,
                "success": False,
                "error": str(exc),
                "duration_ms": duration_ms,
            }

