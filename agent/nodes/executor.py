"""Tool execution node."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog

from resolveai.agent.state import AgentState
from resolveai.agent.tools.registry import FAKE_CUSTOMERS, ToolRegistry
from resolveai.config import get_settings

logger = structlog.get_logger()


class ToolExecutorNode:
    """Execute a single tool from the action plan."""

    CONFIRMATION_GATED_TOOLS = {"process_refund", "change_subscription", "reschedule_delivery"}

    def __init__(self, registry: ToolRegistry | None = None) -> None:
        self.registry = registry or ToolRegistry()

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        bound_logger = logger.bind(session_id=state["session_id"], node="executor")
        if state["current_step"] >= len(state["action_plan"]):
            bound_logger.info("executor.noop")
            return {}

        tool_name = state["action_plan"][state["current_step"]]
        tool_input = self._build_tool_input(tool_name, state)
        tool_results = list(state["tool_results"])
        actions_taken = list(state["actions_taken"])

        if tool_name in self.CONFIRMATION_GATED_TOOLS and state["intent_confidence"] < get_settings().confidence_autonomous_threshold:
            pending_result = {
                "tool_name": tool_name,
                "tool_input": tool_input,
                "success": False,
                "pending_confirmation": True,
                "message": "Action requires explicit confirmation before execution.",
                "duration_ms": 0,
            }
            tool_results.append(pending_result)
            actions_taken.append(
                {
                    "tool_name": tool_name,
                    "tool_input": tool_input,
                    "status": "pending_confirmation",
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )
            bound_logger.info("executor.pending_confirmation", tool_name=tool_name, tool_input=tool_input)
            return {"tool_results": tool_results, "actions_taken": actions_taken}

        result = await self.registry.invoke(tool_name, log_context={"session_id": state["session_id"]}, **tool_input)
        result["pending_confirmation"] = False
        tool_results.append(result)

        actions_taken.append(
            {
                "tool_name": tool_name,
                "tool_input": tool_input,
                "tool_output": result,
                "status": "executed" if result.get("success") else "failed",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

        bound_logger.info("executor.step_completed", tool_name=tool_name, success=result.get("success", False))
        return {
            "tool_results": tool_results,
            "actions_taken": actions_taken,
            "current_step": state["current_step"] + 1,
        }

    def _build_tool_input(self, tool_name: str, state: AgentState) -> dict[str, Any]:
        if tool_name == "get_customer_info":
            return {"customer_id": state["customer_id"]}
        if tool_name == "update_customer_notes":
            return {
                "customer_id": state["customer_id"],
                "note": f"[{state['intent']}] {state['raw_message'][:180]}",
            }
        if tool_name == "get_customer_orders":
            return {"customer_id": state["customer_id"], "limit": 5}
        if tool_name == "get_order_status":
            return {"order_id": self._get_order_id(state)}
        if tool_name == "reschedule_delivery":
            return {"order_id": self._get_order_id(state), "new_date": state["entities"].get("new_date", "2026-04-25")}
        if tool_name == "get_payment_history":
            return {"customer_id": state["customer_id"], "limit": 5}
        if tool_name == "process_refund":
            return {
                "order_id": self._get_order_id(state),
                "amount": self._get_refund_amount(state),
                "reason": state["entities"].get("reason", state["raw_message"][:120]),
            }
        if tool_name == "get_subscription_info":
            return {"customer_id": state["customer_id"]}
        if tool_name == "change_subscription":
            return {"customer_id": state["customer_id"], "new_plan": state["entities"].get("new_plan", "pro")}
        if tool_name == "create_ticket":
            return {
                "customer_id": state["customer_id"],
                "category": state["intent"],
                "description": state["raw_message"][:500],
                "priority": self._get_ticket_priority(state),
            }
        if tool_name == "get_ticket_status":
            ticket_result = self._find_last_tool_result("create_ticket", state)
            return {"ticket_id": ticket_result.get("ticket_id", "T001")}
        if tool_name == "escalate_to_human":
            return {
                "session_id": state["session_id"],
                "reason": state.get("escalation_reason") or f"Escalation requested for intent {state['intent']}",
                "context_summary": self._build_context_summary(state),
            }
        if tool_name == "send_email":
            email = self._get_customer_email(state)
            return {
                "to": email,
                "subject": self._build_email_subject(state),
                "body": self._build_email_body(state),
            }
        if tool_name == "notify_slack_channel":
            return {
                "channel": self._get_slack_channel(state),
                "message": self._build_context_summary(state),
                "urgency": "high" if state["intent"] in {"REFUND", "TECHNICAL"} else "normal",
            }
        return {}

    def _get_order_id(self, state: AgentState) -> str:
        if state["entities"].get("order_id"):
            return str(state["entities"]["order_id"])

        orders_result = self._find_last_tool_result("get_customer_orders", state)
        orders = orders_result.get("orders", [])
        if orders:
            return orders[0]["order_id"]
        return "O001"

    def _get_refund_amount(self, state: AgentState) -> float:
        if state["entities"].get("amount") is not None:
            return float(state["entities"]["amount"])

        order_id = self._get_order_id(state)
        order = self._find_last_tool_result("get_order_status", state)
        if order.get("success"):
            return float(order.get("total_amount", 0.0))
        return float(FAKE_CUSTOMERS.get(state["customer_id"], {}).get("total_spent", 0.0) / 10)

    def _get_ticket_priority(self, state: AgentState) -> str:
        if state["intent"] in {"TECHNICAL", "REFUND"}:
            return "high"
        if state["intent"] == "ACCOUNT":
            return "medium"
        return "low"

    def _get_customer_email(self, state: AgentState) -> str:
        customer_info = self._find_last_tool_result("get_customer_info", state)
        if customer_info.get("email"):
            return str(customer_info["email"])
        return str(FAKE_CUSTOMERS.get(state["customer_id"], {}).get("email", "support@example.com"))

    def _build_email_subject(self, state: AgentState) -> str:
        if state["intent"] == "REFUND":
            return "Update on your refund request"
        if state["intent"] == "BILLING":
            return "Billing account update"
        return "Support request update"

    def _build_email_body(self, state: AgentState) -> str:
        return (
            f"Customer {state['customer_name']} ({state['customer_id']})\n"
            f"Intent: {state['intent']}\n"
            f"Summary: {state['raw_message'][:200]}"
        )

    def _get_slack_channel(self, state: AgentState) -> str:
        if state["intent"] == "TECHNICAL":
            return "#support-tech"
        if state["intent"] == "REFUND":
            return "#support-escalations"
        return "#support-ops"

    def _build_context_summary(self, state: AgentState) -> str:
        return (
            f"Customer={state['customer_id']} intent={state['intent']} "
            f"message={state['raw_message'][:160]}"
        )

    def _find_last_tool_result(self, tool_name: str, state: AgentState) -> dict[str, Any]:
        for result in reversed(state["tool_results"]):
            if result.get("tool_name") == tool_name and result.get("success"):
                return result
        return {}

