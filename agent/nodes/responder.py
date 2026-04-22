"""Response generation node."""

from __future__ import annotations

from typing import Any

import structlog
from anthropic import AsyncAnthropic

from resolveai.agent.state import AgentState
from resolveai.config import get_settings

logger = structlog.get_logger()


class ResponderNode:
    """Generate customer-facing Russian responses."""

    SYSTEM_PROMPT = """
Ты опытный специалист службы поддержки.
Пиши по-русски, кратко, дружелюбно и профессионально.
Всегда объясняй:
1. Что уже сделано.
2. Какие будут следующие шаги.

Никогда не упоминай ИИ, бота, автоматизацию, модель или внутренние системы.
""".strip()

    def __init__(self) -> None:
        settings = get_settings()
        self.client = AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model_name = settings.model_name
        self.max_tokens = min(settings.max_tokens, 350)

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        message = await self.compose(state, mode="autonomous")
        return {"final_response": message, "response_ready": True}

    async def compose(self, state: AgentState, mode: str) -> str:
        bound_logger = logger.bind(session_id=state["session_id"], node="responder", mode=mode)
        try:
            response = await self.client.messages.create(
                model=self.model_name,
                max_tokens=self.max_tokens,
                system=self.SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": self._build_prompt(state, mode),
                    }
                ],
            )
            text = "".join(getattr(block, "text", "") for block in response.content if getattr(block, "type", "") == "text").strip()
            if text:
                bound_logger.info("responder.completed")
                return text
        except Exception as exc:  # pragma: no cover - network fallback
            bound_logger.warning("responder.fallback", error=str(exc))
        return self._fallback_response(state, mode)

    def _build_prompt(self, state: AgentState, mode: str) -> str:
        actions_summary = "\n".join(
            f"- {action.get('tool_name')}: {action.get('status')}"
            for action in state.get("actions_taken", [])
        ) or "- действий пока нет"

        tool_summary = "\n".join(
            f"- {result.get('tool_name')}: success={result.get('success')} error={result.get('error', '')}"
            for result in state.get("tool_results", [])
        ) or "- результатов пока нет"

        return (
            f"Режим ответа: {mode}\n"
            f"Имя клиента: {state['customer_name']}\n"
            f"Интент: {state['intent']}\n"
            f"Сообщение клиента: {state['raw_message']}\n"
            f"Выполненные действия:\n{actions_summary}\n"
            f"Результаты инструментов:\n{tool_summary}\n"
            f"Причина эскалации: {state.get('escalation_reason') or 'нет'}\n"
            f"Нужна ли эскалация: {state.get('escalate_to_human')}\n"
            f"Нужно ли подтверждение: {state.get('requires_confirmation')}\n"
        )

    def _fallback_response(self, state: AgentState, mode: str) -> str:
        done_actions = [action["tool_name"] for action in state.get("actions_taken", []) if action.get("status") == "executed"]
        pending_actions = [action["tool_name"] for action in state.get("actions_taken", []) if action.get("status") == "pending_confirmation"]

        if mode == "confirm":
            action_text = self._humanize_action(pending_actions[0] if pending_actions else "change")
            return (
                f"Я подготовил решение по вашему запросу. "
                f"Подтвердите, пожалуйста, что можно {action_text}. "
                "После подтверждения сразу завершу обработку и сообщу результат."
            )

        if mode == "escalate":
            eta = self._get_escalation_eta(state)
            reason = state.get("escalation_reason") or "нужна дополнительная проверка"
            return (
                f"Я уже передал ваш запрос специалисту, потому что {reason.lower()}. "
                f"Ожидаемое время ответа: около {eta} минут. "
                "Если появятся дополнительные детали, можно отправить их в этом чате."
            )

        actions_text = ", ".join(self._humanize_action(name) for name in done_actions) if done_actions else "проверил данные по обращению"
        next_step = "Если понадобится, я могу помочь с дополнительной проверкой."
        if state["intent"] == "ORDER_STATUS":
            next_step = "Если статус не изменится, я помогу оформить дополнительную проверку."
        elif state["intent"] == "REFUND":
            next_step = "Если потребуется, я пришлю обновление по возврату и подтверждение на почту."
        elif state["intent"] == "TECHNICAL":
            next_step = "Как только будет новое обновление по заявке, я сообщу вам здесь."

        return f"Я {actions_text}. Следующий шаг: {next_step}"

    def _humanize_action(self, action_name: str) -> str:
        mapping = {
            "get_customer_info": "проверил ваш профиль",
            "get_customer_orders": "проверил последние заказы",
            "get_order_status": "проверил статус заказа",
            "reschedule_delivery": "перенести доставку",
            "process_refund": "оформить возврат",
            "get_payment_history": "проверил историю платежей",
            "get_subscription_info": "проверил параметры подписки",
            "change_subscription": "изменить тариф",
            "create_ticket": "создал заявку",
            "notify_slack_channel": "передал запрос профильной команде",
            "send_email": "отправил подтверждение на почту",
            "update_customer_notes": "зафиксировал детали обращения",
        }
        return mapping.get(action_name, "обновить запрос")

    def _get_escalation_eta(self, state: AgentState) -> int:
        for result in reversed(state.get("tool_results", [])):
            if result.get("tool_name") == "escalate_to_human" and result.get("eta_minutes"):
                return int(result["eta_minutes"])
        return 15
