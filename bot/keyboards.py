"""Reusable inline keyboards."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def confirm_keyboard() -> InlineKeyboardMarkup:
    """Return confirmation buttons."""

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Yes ✅", callback_data="confirm:yes"),
                InlineKeyboardButton(text="No ❌", callback_data="confirm:no"),
            ]
        ]
    )


def after_resolution_keyboard() -> InlineKeyboardMarkup:
    """Return post-resolution buttons."""

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Problem solved ✅", callback_data="resolution:done"),
                InlineKeyboardButton(text="Still have issues 🔄", callback_data="resolution:retry"),
            ]
        ]
    )

