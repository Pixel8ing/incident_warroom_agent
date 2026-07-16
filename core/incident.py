"""Incident lifecycle management.

Encapsulates the business logic for creating, transitioning, and enriching
incidents. This module intentionally has no Flask/Slack/GitHub imports —
it operates purely on the typed models in `core.models` and delegates all
I/O to the storage layer and injected tool clients, keeping the domain
logic testable in isolation (clean architecture boundary).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from rich.logging import RichHandler
import logging

from core.models import (
    GitHubCommitRef,
    GitHubDeployRef,
    Incident,
    IncidentStatus,
    IncidentTimelineEvent,
    LogEntry,
    WebhookPayload,
)
from core.storage import IncidentStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("incident")


# Terminal states from which no further transitions are allowed.
_TERMINAL_STATES = {IncidentStatus.CLOSED}

# Legal forward transitions for incident status. Prevents accidental
# regressions (e.g. resolved -> triggered) caused by out-of-order events.
_ALLOWED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.TRIGGERED: {IncidentStatus.ACKNOWLEDGED, IncidentStatus.INVESTIGATING},
    IncidentStatus.ACKNOWLEDGED: {IncidentStatus.INVESTIGATING},
    IncidentStatus.INVESTIGATING: {IncidentStatus.MITIGATED, IncidentStatus.RESOLVED},
    IncidentStatus.MITIGATED: {IncidentStatus.RESOLVED},
    IncidentStatus.RESOLVED: {IncidentStatus.CLOSED},
    IncidentStatus.CLOSED: set(),
}


class InvalidStateTransition(Exception):
    """Raised when an incident status transition is not permitted."""


class IncidentManager:
    """Coordinates incident creation and state transitions against storage."""

    def __init__(self, storage: IncidentStorage) -> None:
        self._storage = storage

    def create_from_webhook(self, payload: WebhookPayload) -> Incident:
        """Create and persist a new incident from a normalized webhook payload.

        Args:
            payload: Normalized alert payload from the trigger layer.

        Returns:
            The newly created and persisted Incident.
        """
        incident = Incident(
            id=str(uuid.uuid4()),
            title=payload.title,
            description=payload.description,
            severity=payload.severity,
            service=payload.service,
            source=payload.source,
            external_id=payload.external_id,
        )
        incident.timeline.append(
            IncidentTimelineEvent(
                actor="system",
                action="incident_created",
                details=f"Created from {payload.source.value} webhook",
            )
        )
        self._storage.save(incident)
        logger.info("Created incident %s for service=%s severity=%s", incident.id, incident.service, incident.severity)
        return incident

    def transition(self, incident_id: str, new_status: IncidentStatus, actor: str = "agent") -> Incident:
        """Move an incident to a new status, enforcing the legal state machine.

        Args:
            incident_id: Identifier of the incident to update.
            new_status: Target status.
            actor: Who/what triggered the transition, for the timeline.

        Raises:
            KeyError: If the incident does not exist.
            InvalidStateTransition: If the transition is not permitted.
        """
        incident = self._storage.get(incident_id)
        if incident.status in _TERMINAL_STATES:
            raise InvalidStateTransition(f"Incident {incident_id} is already in terminal state {incident.status}")
        if new_status not in _ALLOWED_TRANSITIONS.get(incident.status, set()):
            raise InvalidStateTransition(
                f"Cannot transition incident {incident_id} from {incident.status} to {new_status}"
            )

        previous_status = incident.status
        incident.status = new_status
        incident.updated_at = datetime.now(timezone.utc)
        if new_status == IncidentStatus.RESOLVED:
            incident.resolved_at = incident.updated_at

        incident.timeline.append(
            IncidentTimelineEvent(
                actor=actor,
                action="status_change",
                details=f"{previous_status.value} -> {new_status.value}",
            )
        )
        self._storage.save(incident)
        logger.info("Incident %s transitioned %s -> %s", incident_id, previous_status, new_status)
        return incident

    def attach_logs(self, incident_id: str, logs: list[LogEntry]) -> Incident:
        """Attach fetched log entries to an incident's investigation context."""
        incident = self._storage.get(incident_id)
        incident.log_snippets.extend(logs)
        incident.updated_at = datetime.now(timezone.utc)
        self._storage.save(incident)
        logger.info("Attached %d log entries to incident %s", len(logs), incident_id)
        return incident

    def attach_github_context(
        self,
        incident_id: str,
        commits: list[GitHubCommitRef] | None = None,
        deploys: list[GitHubDeployRef] | None = None,
    ) -> Incident:
        """Attach related commits/deploys surfaced during investigation."""
        incident = self._storage.get(incident_id)
        if commits:
            incident.related_commits.extend(commits)
        if deploys:
            incident.related_deploys.extend(deploys)
        incident.updated_at = datetime.now(timezone.utc)
        self._storage.save(incident)
        logger.info(
            "Attached %d commits and %d deploys to incident %s",
            len(commits or []),
            len(deploys or []),
            incident_id,
        )
        return incident

    def link_slack_thread(self, incident_id: str, channel_id: str, thread_ts: str) -> Incident:
        """Record the Slack war room channel/thread associated with an incident."""
        incident = self._storage.get(incident_id)
        incident.slack_channel_id = channel_id
        incident.slack_thread_ts = thread_ts
        incident.updated_at = datetime.now(timezone.utc)
        self._storage.save(incident)
        return incident
