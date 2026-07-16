"""Log retrieval tool.

Fetches recent log lines for a service from the configured log backend
(e.g. Datadog, Loki, CloudWatch) and normalizes them into `LogEntry` models
for attachment to an incident. This module exposes a small interface so it
can be registered as a Claude Code agent tool.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import requests
from rich.logging import RichHandler

from core.models import LogEntry

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("log_fetcher")

DEFAULT_LOOKBACK_MINUTES = 30
DEFAULT_MAX_LINES = 200


class LogFetchError(Exception):
    """Raised when the log backend cannot be reached or returns an error."""


def fetch_recent_logs(
    service: str,
    lookback_minutes: int = DEFAULT_LOOKBACK_MINUTES,
    max_lines: int = DEFAULT_MAX_LINES,
) -> list[LogEntry]:
    """Fetch recent logs for a service, for attaching to an incident.

    Args:
        service: Name of the service to query logs for.
        lookback_minutes: How far back to search.
        max_lines: Upper bound on returned log entries.

    Returns:
        A list of normalized LogEntry records, newest first.

    Raises:
        LogFetchError: If the log backend request fails.
    """
    base_url = os.environ.get("LOG_BACKEND_URL")
    api_key = os.environ.get("LOG_BACKEND_API_KEY")
    if not base_url or not api_key:
        logger.warning("LOG_BACKEND_URL/LOG_BACKEND_API_KEY not configured; returning no logs")
        return []

    since = datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes)
    try:
        response = requests.get(
            f"{base_url}/logs",
            params={"service": service, "since": since.isoformat(), "limit": max_lines},
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Failed to fetch logs for service=%s", service)
        raise LogFetchError(f"Log backend request failed: {exc}") from exc

    raw_entries = response.json().get("entries", [])
    entries = [
        LogEntry(
            timestamp=datetime.fromisoformat(e["timestamp"]),
            level=e.get("level", "INFO"),
            service=service,
            message=e.get("message", ""),
            metadata=e.get("metadata", {}),
        )
        for e in raw_entries
    ]
    logger.info("Fetched %d log entries for service=%s (lookback=%dm)", len(entries), service, lookback_minutes)
    return entries
