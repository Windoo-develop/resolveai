"""Confidence scoring for autonomous support actions."""

from __future__ import annotations

from typing import Any

import structlog

from resolveai.agent.state import AgentState
from resolveai.config import get_settings

logger = structlog.get_logger()


class ConfidenceEngine:
    """Calculate the agent confidence score and execution mode."""

    HIGH_RISK_ACTIONS = {"process_refund", "change_subscription"}
    MEDIUM_RISK_ACTIONS = {"reschedule_delivery"}

    def calculate(self, state: AgentState) -> float:
        """Calculate a weighted confidence score."""

        intent_confidence = float(state.get("intent_confidence", 0.0))
        data_completeness = self._get_data_completeness(state)
        action_risk = self.get_action_risk(state.get("actions_taken", []))
        historical_success = self._get_historical_success(state.get("customer_history", []))

        score = (
            intent_confidence * 0.3
            + data_completeness * 0.3
            + action_risk * 0.2
            + historical_success * 0.2
        )

        bounded_score = max(0.0, min(score, 1.0))
        logger.info(
            "confidence.calculated",
            session_id=state["session_id"],
            score=bounded_score,
            intent_confidence=intent_confidence,
            data_completeness=data_completeness,
            action_risk=action_risk,
            historical_success=historical_success,
        )
        return bounded_score

    def get_decision(self, score: float) -> str:
        """Map confidence to a decision band."""

        settings = get_settings()
        if score >= settings.confidence_autonomous_threshold:
            return "autonomous"
        if score >= settings.confidence_confirm_threshold:
            return "confirm"
        return "escalate"

    def get_action_risk(self, actions_taken: list[dict[str, Any]]) -> float:
        """Return a normalized action risk score."""

        if not actions_taken:
            return 0.8

        action_names = {action.get("tool_name") for action in actions_taken}
        if action_names & self.HIGH_RISK_ACTIONS:
            return 0.3
        if action_names & self.MEDIUM_RISK_ACTIONS:
            return 0.6
        return 0.9

    def _get_data_completeness(self, state: AgentState) -> float:
        results = state.get("tool_results", [])
        if not results:
            return 0.35

        successful = 0
        total = 0
        for result in results:
            total += 1
            if result.get("success") or result.get("pending_confirmation"):
                successful += 1
        return successful / total if total else 0.0

    def _get_historical_success(self, history: list[dict[str, Any]]) -> float:
        if not history:
            return 0.7

        resolved = sum(1 for item in history if item.get("resolved"))
        return max(0.3, min(resolved / len(history), 1.0))

