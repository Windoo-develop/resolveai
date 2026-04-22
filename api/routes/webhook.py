"""Webhook routes for external channels."""

from __future__ import annotations

from typing import Any

import structlog
from aiogram.types import Update
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from resolveai.agent.graph import process_support_request
from resolveai.bot.main import get_bot, get_dispatcher, get_webhook_secret

logger = structlog.get_logger()
router = APIRouter(tags=["webhooks"])


class IncomingMessageRequest(BaseModel):
    """Payload for the generic message webhook."""

    customer_id: str = Field(..., examples=["C001"])
    channel: str = Field(..., examples=["web", "email", "telegram"])
    message: str
    session_id: str
    customer_name: str | None = None


@router.post("/webhook/message")
async def webhook_message(payload: IncomingMessageRequest) -> dict[str, Any]:
    """Receive a customer message from any supported channel."""

    result = await process_support_request(
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        channel=payload.channel,
        message=payload.message,
        session_id=payload.session_id,
    )
    return {
        "response": result["response"],
        "escalated": result["escalated"],
        "actions_taken": result["actions_taken"],
        "confidence": result["confidence"],
        "ticket_id": result["ticket_id"],
        "requires_confirmation": result["requires_confirmation"],
    }


@router.post("/webhook/telegram")
async def telegram_webhook(request: Request) -> dict[str, bool]:
    """Receive Telegram updates in webhook mode."""

    expected_secret = get_webhook_secret()
    provided_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if expected_secret and provided_secret != expected_secret:
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret.")

    raw_update = await request.json()
    update = Update.model_validate(raw_update, context={"bot": get_bot()})
    await get_dispatcher().feed_update(get_bot(), update)
    logger.info("telegram.webhook.received")
    return {"ok": True}

