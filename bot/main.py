"""Telegram bot entry point."""

from __future__ import annotations

import asyncio
import os

import structlog
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from resolveai.api.middleware import configure_logging
from resolveai.config import get_settings

configure_logging()
logger = structlog.get_logger()

_bot: Bot | None = None
_dispatcher: Dispatcher | None = None


def get_bot() -> Bot:
    """Return a shared bot instance."""

    global _bot
    if _bot is None:
        settings = get_settings()
        _bot = Bot(
            token=settings.telegram_bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
    return _bot


def get_dispatcher() -> Dispatcher:
    """Return a shared dispatcher instance."""

    global _dispatcher
    if _dispatcher is None:
        from resolveai.bot.handlers.callbacks import router as callbacks_router
        from resolveai.bot.handlers.messages import router as messages_router

        _dispatcher = Dispatcher()
        _dispatcher.include_router(messages_router)
        _dispatcher.include_router(callbacks_router)
    return _dispatcher


def get_webhook_url() -> str | None:
    """Return the Telegram webhook URL from the environment."""

    return os.getenv("TELEGRAM_WEBHOOK_URL")


def get_webhook_secret() -> str | None:
    """Return the Telegram webhook secret token from the environment."""

    return os.getenv("TELEGRAM_WEBHOOK_SECRET")


async def setup_webhook() -> None:
    """Set the bot webhook when a public URL is configured."""

    webhook_url = get_webhook_url()
    if not webhook_url:
        logger.info("bot.webhook.skipped", reason="TELEGRAM_WEBHOOK_URL is not set")
        return

    try:
        await get_bot().set_webhook(
            url=webhook_url,
            secret_token=get_webhook_secret(),
            drop_pending_updates=False,
        )
        logger.info("bot.webhook.configured", webhook_url=webhook_url)
    except Exception as exc:  # pragma: no cover - external API safety net
        logger.warning("bot.webhook.failed", error=str(exc), webhook_url=webhook_url)


async def shutdown_bot() -> None:
    """Close the shared bot session."""

    global _bot, _dispatcher
    if _bot is not None:
        await _bot.session.close()
        logger.info("bot.stopped")
    _bot = None
    _dispatcher = None


async def main() -> None:
    """Webhook-mode bot process for production supervision."""

    get_dispatcher()
    get_bot()
    await setup_webhook()
    logger.info("bot.ready")
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
