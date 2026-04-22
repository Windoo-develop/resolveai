"""Telegram callback handlers."""

from __future__ import annotations

from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.types import CallbackQuery

from resolveai.agent.nodes.responder import ResponderNode
from resolveai.agent.tools.registry import ToolRegistry
from resolveai.bot.keyboards import after_resolution_keyboard
from resolveai.memory.short_term import get_short_term_memory

router = Router()

_registry = ToolRegistry()
_responder = ResponderNode()


def _resolve_session_id(callback: CallbackQuery) -> str:
    user_id = callback.from_user.id if callback.from_user else callback.message.chat.id
    return f"telegram:{user_id}"


@router.callback_query(F.data.startswith("confirm:"))
async def handle_confirmation(callback: CallbackQuery) -> None:
    """Handle Yes/No confirmation callbacks."""

    session_id = _resolve_session_id(callback)
    memory = get_short_term_memory()
    state = await memory.get_session(session_id)

    if state is None:
        await callback.answer("Session expired.", show_alert=True)
        if callback.message:
            await callback.message.edit_text("Сессия подтверждения уже завершена. Опишите запрос ещё раз.")
        return

    decision = (callback.data or "").split(":", maxsplit=1)[-1]
    if decision == "yes":
        updated_state = await _execute_pending_actions(state)
        await memory.save_session(session_id, updated_state)
        if callback.message:
            await callback.message.edit_text(updated_state["final_response"], reply_markup=after_resolution_keyboard())
        await callback.answer("Confirmed.")
        return

    cancelled_state = dict(state)
    cancelled_state["requires_confirmation"] = False
    cancelled_state["response_ready"] = True
    cancelled_state["final_response"] = (
        "Понял, действие выполнять не буду. "
        "Если хотите, я могу помочь проверить детали заказа или передать вопрос специалисту."
    )
    await memory.save_session(session_id, cancelled_state)
    if callback.message:
        await callback.message.edit_text(cancelled_state["final_response"], reply_markup=after_resolution_keyboard())
    await callback.answer("Cancelled.")


@router.callback_query(F.data == "resolution:done")
async def resolution_done(callback: CallbackQuery) -> None:
    """Handle positive post-resolution feedback."""

    await callback.answer("Great!")
    if callback.message:
        await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data == "resolution:retry")
async def resolution_retry(callback: CallbackQuery) -> None:
    """Handle negative post-resolution feedback."""

    await callback.answer("Please send more details.")
    if callback.message:
        await callback.message.answer("Опишите, пожалуйста, что именно ещё не получилось, и я продолжу проверку.")


async def _execute_pending_actions(state: dict) -> dict:
    """Execute deferred actions after user confirmation."""

    current_step = int(state.get("current_step", 0))
    tool_results = list(state.get("tool_results", []))
    actions_taken = list(state.get("actions_taken", []))
    action_plan = list(state.get("action_plan", []))

    while current_step < len(action_plan):
        tool_name = action_plan[current_step]
        pending_result = next(
            (
                result
                for result in reversed(tool_results)
                if result.get("tool_name") == tool_name and result.get("pending_confirmation")
            ),
            None,
        )

        if pending_result is not None:
            tool_input = dict(pending_result.get("tool_input", {}))
        else:
            if tool_name == "send_email":
                customer_email = next(
                    (
                        result.get("email")
                        for result in reversed(tool_results)
                        if result.get("tool_name") == "get_customer_info" and result.get("email")
                    ),
                    "support@example.com",
                )
                tool_input = {
                    "to": customer_email,
                    "subject": "Support request confirmation",
                    "body": f"Customer {state['customer_name']} confirmed the requested action.",
                }
            elif tool_name == "update_customer_notes":
                tool_input = {
                    "customer_id": state["customer_id"],
                    "note": f"[confirmed] {state['raw_message'][:180]}",
                }
            elif tool_name == "notify_slack_channel":
                tool_input = {
                    "channel": "#support-ops",
                    "message": f"Customer {state['customer_id']} confirmed follow-up action for intent {state['intent']}.",
                    "urgency": "normal",
                }
            elif tool_name == "create_ticket":
                tool_input = {
                    "customer_id": state["customer_id"],
                    "category": state["intent"],
                    "description": state["raw_message"][:500],
                    "priority": "medium",
                }
            else:
                current_step += 1
                continue

        result = await _registry.invoke(tool_name, log_context={"session_id": state["session_id"]}, **tool_input)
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
        current_step += 1

    updated_state = dict(state)
    updated_state["tool_results"] = tool_results
    updated_state["actions_taken"] = actions_taken
    updated_state["current_step"] = current_step
    updated_state["requires_confirmation"] = False
    updated_state["response_ready"] = True
    updated_state["overall_confidence"] = max(float(updated_state.get("overall_confidence", 0.0)), 0.86)
    updated_state["final_response"] = await _responder.compose(updated_state, mode="autonomous")
    return updated_state
