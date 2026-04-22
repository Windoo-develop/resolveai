"""Mock notification tools."""

from __future__ import annotations

from typing import Any

from resolveai.agent.tools.registry import mock_delay, tool


@tool
async def send_email(to: str, subject: str, body: str) -> dict[str, Any]:
    """Send an email notification."""

    await mock_delay()
    message_id = f"email-{abs(hash((to, subject))) % 1000000:06d}"
    return {"success": True, "to": to, "subject": subject, "body": body, "message_id": message_id}


@tool
async def notify_slack_channel(channel: str, message: str, urgency: str) -> dict[str, Any]:
    """Notify an internal Slack channel."""

    await mock_delay()
    ts = f"1713772800.{abs(hash((channel, urgency))) % 1000000:06d}"
    return {"success": True, "channel": channel, "message": message, "urgency": urgency, "ts": ts}

