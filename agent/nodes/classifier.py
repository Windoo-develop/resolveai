"""Intent classification node."""

from __future__ import annotations

import re
from typing import Any

import structlog
from anthropic import AsyncAnthropic

from resolveai.agent.state import AgentState
from resolveai.config import get_settings

logger = structlog.get_logger()


class IntentClassifierNode:
    """Classify the customer intent and extract entities."""

    SYSTEM_PROMPT = """
Ты работаешь в службе поддержки клиентов интернет-сервиса.
Нужно строго определить намерение клиента и извлечь сущности из сообщения.

Классы намерений:
- ORDER_STATUS
- REFUND
- BILLING
- TECHNICAL
- ACCOUNT
- OTHER

Нужно вернуть tool use с полями:
- intent
- confidence
- entities

Извлекай, если есть:
- order_id
- amount
- dates
- product_names
- new_plan
- reason
""".strip()

    def __init__(self) -> None:
        settings = get_settings()
        self.client = AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model_name = settings.model_name
        self.max_tokens = min(settings.max_tokens, 512)

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        bound_logger = logger.bind(session_id=state["session_id"], node="classifier")
        try:
            result = await self._classify_with_anthropic(state)
            bound_logger.info(
                "classifier.completed",
                intent=result["intent"],
                confidence=result["intent_confidence"],
                entities=result["entities"],
            )
            return result
        except Exception as exc:  # pragma: no cover - network fallback
            bound_logger.warning("classifier.fallback", error=str(exc))
            return self._classify_with_heuristics(state)

    async def _classify_with_anthropic(self, state: AgentState) -> dict[str, Any]:
        message = await self.client.messages.create(
            model=self.model_name,
            max_tokens=self.max_tokens,
            system=self.SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Клиент: {state['customer_name']} ({state['customer_id']})\n"
                        f"Канал: {state['channel']}\n"
                        f"Сообщение: {state['raw_message']}"
                    ),
                }
            ],
            tools=[
                {
                    "name": "classify_intent",
                    "description": "Classify the support intent and extract structured entities.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "intent": {
                                "type": "string",
                                "enum": ["ORDER_STATUS", "REFUND", "BILLING", "TECHNICAL", "ACCOUNT", "OTHER"],
                            },
                            "confidence": {"type": "number"},
                            "entities": {"type": "object"},
                        },
                        "required": ["intent", "confidence", "entities"],
                    },
                }
            ],
            tool_choice={"type": "tool", "name": "classify_intent"},
        )

        for block in message.content:
            if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == "classify_intent":
                payload = dict(block.input)
                return {
                    "intent": payload["intent"],
                    "intent_confidence": float(payload["confidence"]),
                    "entities": dict(payload["entities"]),
                }
        raise ValueError("Anthropic classifier returned no tool output.")

    def _classify_with_heuristics(self, state: AgentState) -> dict[str, Any]:
        text = state["raw_message"].lower()
        entities = self._extract_entities(state["raw_message"])

        if any(keyword in text for keyword in ["refund", "возврат", "вернуть", "refund", "compensation"]):
            intent = "REFUND"
            confidence = 0.82
        elif any(keyword in text for keyword in ["order", "заказ", "delivery", "доставка", "tracking", "трек"]):
            intent = "ORDER_STATUS"
            confidence = 0.8
        elif any(keyword in text for keyword in ["payment", "billing", "invoice", "subscription", "оплата", "подписк", "тариф"]):
            intent = "BILLING"
            confidence = 0.78
        elif any(keyword in text for keyword in ["bug", "error", "не работает", "ошибка", "сломалось", "crash"]):
            intent = "TECHNICAL"
            confidence = 0.77
        elif any(keyword in text for keyword in ["account", "login", "пароль", "аккаунт", "войти", "email change"]):
            intent = "ACCOUNT"
            confidence = 0.74
        else:
            intent = "OTHER"
            confidence = 0.45

        return {"intent": intent, "intent_confidence": confidence, "entities": entities}

    def _extract_entities(self, message: str) -> dict[str, Any]:
        entities: dict[str, Any] = {}

        order_match = re.search(r"\bO\d{3}\b", message, flags=re.IGNORECASE)
        if order_match:
            entities["order_id"] = order_match.group(0).upper()

        amount_match = re.search(r"(\d+(?:[.,]\d{1,2})?)\s*(?:\$|usd|доллар|руб)?", message, flags=re.IGNORECASE)
        if amount_match:
            entities["amount"] = float(amount_match.group(1).replace(",", "."))

        date_matches = re.findall(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{2}\.\d{2}\.\d{4}\b", message)
        if date_matches:
            entities["dates"] = date_matches
            entities["new_date"] = date_matches[0]

        product_matches = re.findall(r"['\"]([^'\"]{2,50})['\"]", message)
        if product_matches:
            entities["product_names"] = product_matches

        plan_match = re.search(r"\b(starter|pro|business|enterprise)\b", message, flags=re.IGNORECASE)
        if plan_match:
            entities["new_plan"] = plan_match.group(1).lower()

        entities["reason"] = message[:200]
        return entities

