"""Agent state schema."""

from typing import Any, TypedDict


class AgentState(TypedDict):
    """LangGraph state shared by all nodes."""

    # Input
    customer_id: str
    customer_name: str
    channel: str
    raw_message: str
    session_id: str

    # Classification
    intent: str
    intent_confidence: float
    entities: dict[str, Any]

    # Planning
    action_plan: list[str]
    current_step: int

    # Execution
    tool_results: list[dict[str, Any]]
    actions_taken: list[dict[str, Any]]

    # Confidence
    overall_confidence: float
    requires_confirmation: bool
    escalation_reason: str | None

    # Memory
    customer_history: list[dict[str, Any]]
    knowledge_base_results: list[str]

    # Output
    final_response: str
    response_ready: bool
    escalate_to_human: bool

