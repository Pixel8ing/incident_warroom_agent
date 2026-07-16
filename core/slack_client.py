"""Slack integration for the incident war room agent.

Wraps the Slack MCP server tools/API to create war-room channels, post
updates, and thread messages. This module is the only place in the codebase
that should know about Slack's specific API shapes — everything else deals
in plain strings/ids.
"""

from __future__ import annotations

import logging
import os

from rich.logging import RichHandler
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from core.models import Incident

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("slack_client")


class SlackClientError(Exception):
    """Raised when a Slack operation fails after the SDK call completes."""


class SlackWarRoomClient:
    """Thin wrapper around Slack operations needed to run an incident war room.

    In production this should be routed through the Slack MCP server rather
    than calling `slack_sdk` directly; the method signatures here mirror the
    MCP tool contracts so swapping the transport is a small, isolated change.
    """

    def __init__(self, bot_token: str | None = None) -> None:
        # Prefer explicit injection (tests) over environment lookup (prod).
        token = bot_token or os.environ.get("SLACK_BOT_TOKEN")
        if not token:
            raise ValueError("SLACK_BOT_TOKEN is not set; Slack integration cannot start")
        self._client = WebClient(token=token)

    def create_war_room_channel(self, incident: Incident) -> str:
        """Create a dedicated Slack channel for an incident.

        Args:
            incident: The incident to create a war room for.

        Returns:
            The Slack channel id of the newly created channel.

        Raises:
            SlackClientError: If channel creation fails.
        """
        channel_name = f"incident-{incident.id[:8]}-{incident.service}".lower().replace("_", "-")
        try:
            response = self._client.conversations_create(name=channel_name, is_private=False)
        except SlackApiError as exc:
            logger.exception("Failed to create Slack channel for incident %s", incident.id)
            raise SlackClientError(f"Could not create channel: {exc.response['error']}") from exc

        channel_id = response["channel"]["id"]
        logger.info("Created Slack war room channel %s (%s) for incident %s", channel_name, channel_id, incident.id)
        self.post_message(channel_id, self._format_incident_summary(incident))
        return channel_id

    def post_message(self, channel_id: str, text: str, thread_ts: str | None = None) -> str:
        """Post a message to a channel or thread.

        Returns:
            The `ts` (timestamp id) of the posted message, used for threading.
        """
        try:
            response = self._client.chat_postMessage(channel=channel_id, text=text, thread_ts=thread_ts)
        except SlackApiError as exc:
            logger.exception("Failed to post Slack message to channel %s", channel_id)
            raise SlackClientError(f"Could not post message: {exc.response['error']}") from exc

        logger.debug("Posted message to channel %s (thread_ts=%s)", channel_id, thread_ts)
        return response["ts"]

    def post_status_update(self, channel_id: str, thread_ts: str, incident: Incident) -> None:
        """Post an incident status update into the existing war room thread."""
        self.post_message(
            channel_id,
            f":rotating_light: *Status update* — `{incident.status.value}`\n{self._format_incident_summary(incident)}",
            thread_ts=thread_ts,
        )

    @staticmethod
    def _format_incident_summary(incident: Incident) -> str:
        """Render a compact Slack-friendly summary block for an incident."""
        return (
            f"*Incident:* {incident.title}\n"
            f"*Severity:* {incident.severity.value}\n"
            f"*Service:* {incident.service}\n"
            f"*Status:* {incident.status.value}\n"
            f"*ID:* `{incident.id}`"
        )
