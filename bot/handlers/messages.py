"""Telegram message handlers."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import Message
from aiogram.utils.chat_action import ChatActionSender

from resolveai.agent.graph import process_support_request
from resolveai.bot.keyboards import after_resolution_keyboard, confirm_keyboard

router = Router()


def _resolve_customer_id(telegram_user_id: int) -> str:
    return f"C{((telegram_user_id % 5) + 1):03d}"


@router.message(F.text)
async def handle_text_message(message: Message) -> None:
    """Handle any incoming Telegram text message."""

    customer_id = _resolve_customer_id(message.from_user.id if message.from_user else 1)
    customer_name = message.from_user.full_name if message.from_user else "Telegram Customer"
    session_id = f"telegram:{message.from_user.id if message.from_user else message.chat.id}"

    async with ChatActionSender.typing(bot=message.bot, chat_id=message.chat.id):
        result = await process_support_request(
            customer_id=customer_id,
            customer_name=customer_name,
            channel="telegram",
            message=message.text or "",
            session_id=session_id,
        )

    if result["requires_confirmation"]:
        await message.answer(result["response"], reply_markup=confirm_keyboard())
    else:
        await message.answer(result["response"], reply_markup=after_resolution_keyboard())

    if result["escalated"]:
        await message.answer("Connecting to operator...")

