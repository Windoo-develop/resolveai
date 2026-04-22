"""Action planning node."""

from __future__ import annotations

from typing import Any

import structlog

from resolveai.agent.state import AgentState

logger = structlog.get_logger()


class ActionPlannerNode:
    """Build an ordered tool plan for the detected intent."""

    PLAN_LIBRARY: dict[str, list[str]] = {
        "ORDER_STATUS": ["get_customer_info", "get_customer_orders", "get_order_status", "update_customer_notes"],
        "REFUND": ["get_customer_info", "get_order_status", "get_payment_history", "process_refund", "send_email", "create_ticket"],
        "BILLING": ["get_customer_info", "get_payment_history", "get_subscription_info", "change_subscription", "send_email"],
        "TECHNICAL": ["get_customer_info", "create_ticket", "notify_slack_channel", "update_customer_notes"],
        "ACCOUNT": ["get_customer_info", "update_customer_notes", "create_ticket", "notify_slack_channel"],
        "OTHER": ["create_ticket", "escalate_to_human"],
    }

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        plan = list(self.PLAN_LIBRARY.get(state["intent"], ["create_ticket"]))

        if state["intent"] == "BILLING" and not state["entities"].get("new_plan"):
            plan = [tool_name for tool_name in plan if tool_name != "change_subscription"]
        if state["intent"] == "ORDER_STATUS" and state["entities"].get("new_date"):
            plan.insert(3, "reschedule_delivery")

        logger.info("planner.completed", session_id=state["session_id"], intent=state["intent"], plan=plan)
        return {"action_plan": plan, "current_step": 0}

