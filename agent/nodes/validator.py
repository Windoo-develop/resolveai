"""Execution validation node."""

from __future__ import annotations

from typing import Any

import structlog

from resolveai.agent.confidence import ConfidenceEngine
from resolveai.agent.state import AgentState
from resolveai.config import get_settings

logger = structlog.get_logger()


class ValidatorNode:
    """Validate execution results and set confidence routing fields."""

    CRITICAL_TOOLS: dict[str, set[str]] = {
        "ORDER_STATUS": {"get_order_status"},
        "REFUND": {"get_order_status"},
        "BILLING": {"get_payment_history"},
        "TECHNICAL": {"create_ticket"},
        "ACCOUNT": {"get_customer_info"},
        "OTHER": set(),
    }

    def __init__(self, confidence_engine: ConfidenceEngine | None = None) -> None:
        self.confidence_engine = confidence_engine or ConfidenceEngine()

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        bound_logger = logger.bind(session_id=state["session_id"], node="validator")
        settings = get_settings()
        tool_results = state["tool_results"]
        critical_failures = self._get_critical_failures(state)
        pending_confirmation = any(item.get("pending_confirmation") for item in tool_results)
        explicit_limit_failure = any(
            "autonomous limit" in str(item.get("error", "")).lower() for item in tool_results if not item.get("success")
        )

        score = self.confidence_engine.calculate(state)

        escalation_reason = state.get("escalation_reason")
        if critical_failures:
            score = min(score, settings.confidence_confirm_threshold - 0.05)
            escalation_reason = f"Critical tools failed: {', '.join(sorted(critical_failures))}"
        elif explicit_limit_failure:
            score = min(score, settings.confidence_confirm_threshold - 0.1)
            escalation_reason = "Requested action exceeds autonomous limit."
        elif pending_confirmation:
            score = min(max(score, settings.confidence_confirm_threshold + 0.05), settings.confidence_autonomous_threshold - 0.01)

        decision = self.confidence_engine.get_decision(score)
        requires_confirmation = decision == "confirm"
        escalate_to_human = decision == "escalate"

        bound_logger.info(
            "validator.completed",
            score=score,
            decision=decision,
            critical_failures=sorted(critical_failures),
            pending_confirmation=pending_confirmation,
        )
        return {
            "overall_confidence": score,
            "requires_confirmation": requires_confirmation,
            "escalate_to_human": escalate_to_human,
            "escalation_reason": escalation_reason,
            "response_ready": decision == "autonomous",
        }

    def _get_critical_failures(self, state: AgentState) -> set[str]:
        required_tools = self.CRITICAL_TOOLS.get(state["intent"], set())
        failures: set[str] = set()
        for tool_name in required_tools:
            matched = [result for result in state["tool_results"] if result.get("tool_name") == tool_name]
            if not matched:
                failures.add(tool_name)
                continue
            if not any(result.get("success") or result.get("pending_confirmation") for result in matched):
                failures.add(tool_name)
        return failures

