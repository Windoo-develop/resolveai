"""ResolveAI LangGraph workflow."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog
from langgraph.graph import END, START, StateGraph

try:  # LangGraph v0.x naming differs across minor releases.
    from langgraph.checkpoint.memory import MemorySaver
except ImportError:  # pragma: no cover - compatibility fallback
    from langgraph.checkpoint.memory import InMemorySaver as MemorySaver

from resolveai.agent.nodes import (
    ActionPlannerNode,
    IntentClassifierNode,
    ResponderNode,
    ToolExecutorNode,
    ValidatorNode,
)
from resolveai.agent.state import AgentState
from resolveai.agent.tools.registry import ToolRegistry, get_customer_name
from resolveai.db.models import ActionLog, Ticket
from resolveai.db.session import session_scope
from resolveai.memory.long_term import get_long_term_memory
from resolveai.memory.short_term import get_short_term_memory

logger = structlog.get_logger()

_graph = None
_registry = ToolRegistry()
_classifier = IntentClassifierNode()
_planner = ActionPlannerNode()
_executor = ToolExecutorNode(_registry)
_validator = ValidatorNode()
_responder = ResponderNode()


def build_agent_graph():
    """Build the ResolveAI state graph."""

    graph_builder = StateGraph(AgentState)
    graph_builder.add_node("classifier", _classifier)
    graph_builder.add_node("planner", _planner)
    graph_builder.add_node("executor", _executor)
    graph_builder.add_node("validator", _validator)
    graph_builder.add_node("responder", _responder)
    graph_builder.add_node("confirm_node", confirm_node)
    graph_builder.add_node("escalate_node", escalate_node)

    graph_builder.add_edge(START, "classifier")
    graph_builder.add_conditional_edges(
        "classifier",
        route_after_classifier,
        {
            "planner": "planner",
            "escalate_node": "escalate_node",
        },
    )
    graph_builder.add_edge("planner", "executor")
    graph_builder.add_conditional_edges(
        "executor",
        route_after_executor,
        {
            "executor": "executor",
            "validator": "validator",
        },
    )
    graph_builder.add_conditional_edges(
        "validator",
        route_after_validator,
        {
            "responder": "responder",
            "confirm_node": "confirm_node",
            "escalate_node": "escalate_node",
        },
    )
    graph_builder.add_edge("responder", END)
    graph_builder.add_edge("confirm_node", END)
    graph_builder.add_edge("escalate_node", END)
    return graph_builder.compile(checkpointer=MemorySaver())


def get_agent_graph():
    """Return a compiled singleton graph."""

    global _graph
    if _graph is None:
        _graph = build_agent_graph()
    return _graph


def route_after_classifier(state: AgentState) -> str:
    """Route OTHER intents directly to escalation."""

    return "escalate_node" if state["intent"] == "OTHER" else "planner"


def route_after_executor(state: AgentState) -> str:
    """Keep executing until the plan is done or confirmation is required."""

    if state["tool_results"] and state["tool_results"][-1].get("pending_confirmation"):
        return "validator"
    if state["current_step"] < len(state["action_plan"]):
        return "executor"
    return "validator"


def route_after_validator(state: AgentState) -> str:
    """Route based on validated confidence score."""

    if state["overall_confidence"] >= 0.85:
        return "responder"
    if state["overall_confidence"] >= 0.65:
        return "confirm_node"
    return "escalate_node"


async def confirm_node(state: AgentState) -> dict[str, Any]:
    """Generate a confirmation request response."""

    message = await _responder.compose(state, mode="confirm")
    logger.info("graph.confirm_node", session_id=state["session_id"])
    return {
        "final_response": message,
        "response_ready": True,
        "requires_confirmation": True,
    }


async def escalate_node(state: AgentState) -> dict[str, Any]:
    """Escalate the session and prepare a customer-facing handoff message."""

    tool_results = list(state["tool_results"])
    actions_taken = list(state["actions_taken"])
    if not any(result.get("tool_name") == "escalate_to_human" for result in tool_results):
        escalation_result = await _registry.invoke(
            "escalate_to_human",
            log_context={"session_id": state["session_id"]},
            session_id=state["session_id"],
            reason=state.get("escalation_reason") or f"Intent {state['intent']} requires human review.",
            context_summary=_executor._build_context_summary(state),
        )
        tool_results.append(escalation_result)
        actions_taken.append(
            {
                "tool_name": "escalate_to_human",
                "tool_input": escalation_result.get("tool_input", {}),
                "tool_output": escalation_result,
                "status": "executed" if escalation_result.get("success") else "failed",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

    patched_state = {**state, "tool_results": tool_results, "actions_taken": actions_taken, "escalate_to_human": True}
    message = await _responder.compose(patched_state, mode="escalate")
    logger.info("graph.escalate_node", session_id=state["session_id"])
    return {
        "tool_results": tool_results,
        "actions_taken": actions_taken,
        "final_response": message,
        "response_ready": True,
        "escalate_to_human": True,
        "requires_confirmation": False,
    }


async def build_initial_state(
    *,
    customer_id: str,
    customer_name: str | None,
    channel: str,
    raw_message: str,
    session_id: str,
) -> AgentState:
    """Assemble the initial state for a new graph run."""

    long_term_memory = get_long_term_memory()
    customer_history = await long_term_memory.get_customer_history(customer_id)
    query_embedding = await long_term_memory.generate_embedding(raw_message)
    similar_cases = await long_term_memory.search_similar_cases(query_embedding, limit=5)

    return AgentState(
        customer_id=customer_id,
        customer_name=customer_name or get_customer_name(customer_id),
        channel=channel,
        raw_message=raw_message,
        session_id=session_id,
        intent="OTHER",
        intent_confidence=0.0,
        entities={},
        action_plan=[],
        current_step=0,
        tool_results=[],
        actions_taken=[],
        overall_confidence=0.0,
        requires_confirmation=False,
        escalation_reason=None,
        customer_history=customer_history,
        knowledge_base_results=[item.summary for item in similar_cases],
        final_response="",
        response_ready=False,
        escalate_to_human=False,
    )


async def process_support_request(
    *,
    customer_id: str,
    channel: str,
    message: str,
    session_id: str,
    customer_name: str | None = None,
) -> dict[str, Any]:
    """Run the full ResolveAI workflow and persist its outputs."""

    bound_logger = logger.bind(session_id=session_id, customer_id=customer_id, channel=channel)
    graph = get_agent_graph()
    short_term_memory = get_short_term_memory()

    initial_state = await build_initial_state(
        customer_id=customer_id,
        customer_name=customer_name,
        channel=channel,
        raw_message=message,
        session_id=session_id,
    )
    bound_logger.info("graph.invoke.start")
    final_state = await graph.ainvoke(
        initial_state,
        config={"configurable": {"thread_id": session_id}},
    )
    await short_term_memory.save_session(session_id, final_state)

    ticket_id = await persist_ticket(final_state)

    try:
        await get_long_term_memory().save_interaction(
            customer_id,
            {
                "id": ticket_id,
                "intent": final_state["intent"],
                "escalated": final_state["escalate_to_human"],
                "resolved": not final_state["escalate_to_human"] and not final_state["requires_confirmation"],
                "raw_message": final_state["raw_message"],
            },
            final_state["final_response"],
        )
    except Exception as exc:  # pragma: no cover - database/network safety net
        bound_logger.warning("long_term_memory.save_failed", error=str(exc))

    bound_logger.info(
        "graph.invoke.completed",
        confidence=final_state["overall_confidence"],
        escalated=final_state["escalate_to_human"],
        requires_confirmation=final_state["requires_confirmation"],
        ticket_id=ticket_id,
    )
    return {
        "response": final_state["final_response"],
        "escalated": final_state["escalate_to_human"],
        "actions_taken": final_state["actions_taken"],
        "confidence": final_state["overall_confidence"],
        "ticket_id": ticket_id,
        "requires_confirmation": final_state["requires_confirmation"],
        "state": final_state,
    }


async def persist_ticket(state: AgentState) -> str:
    """Persist the ticket and associated action logs."""

    try:
        async with session_scope() as session:
            ticket = Ticket(
                session_id=state["session_id"],
                customer_id=state["customer_id"],
                channel=state["channel"],
                raw_message=state["raw_message"],
                intent=state["intent"],
                confidence=state["overall_confidence"],
                actions_taken=state["actions_taken"],
                final_response=state["final_response"],
                escalated=state["escalate_to_human"],
                resolved=not state["escalate_to_human"] and not state["requires_confirmation"],
                resolved_at=datetime.now(UTC) if not state["escalate_to_human"] and not state["requires_confirmation"] else None,
            )
            session.add(ticket)
            await session.flush()

            for result in state["tool_results"]:
                session.add(
                    ActionLog(
                        ticket_id=ticket.id,
                        tool_name=result.get("tool_name", "unknown"),
                        tool_input=result.get("tool_input", {}),
                        tool_output=result,
                        success=bool(result.get("success")),
                        duration_ms=int(result.get("duration_ms", 0)),
                    )
                )

            return ticket.id
    except Exception as exc:  # pragma: no cover - persistence fallback
        fallback_ticket_id = f"local-{state['session_id']}"
        logger.warning("ticket.persist_failed", session_id=state["session_id"], error=str(exc), fallback_ticket_id=fallback_ticket_id)
        return fallback_ticket_id
