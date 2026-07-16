"""Tests for the incident lifecycle state machine in core.incident."""

from __future__ import annotations

import pytest

from core.incident import IncidentManager, InvalidStateTransition
from core.models import AlertSource, IncidentSeverity, IncidentStatus, WebhookPayload


def _make_payload() -> WebhookPayload:
    return WebhookPayload(
        source=AlertSource.PAGERDUTY,
        title="Checkout service 500s spiking",
        severity=IncidentSeverity.SEV1,
        service="checkout",
        external_id="pd-123",
    )


def test_create_from_webhook_persists_incident(incident_manager: IncidentManager):
    incident = incident_manager.create_from_webhook(_make_payload())
    assert incident.status == IncidentStatus.TRIGGERED
    assert incident.timeline[0].action == "incident_created"


def test_valid_transition_updates_status(incident_manager: IncidentManager):
    incident = incident_manager.create_from_webhook(_make_payload())
    updated = incident_manager.transition(incident.id, IncidentStatus.ACKNOWLEDGED)
    assert updated.status == IncidentStatus.ACKNOWLEDGED
    assert updated.timeline[-1].action == "status_change"


def test_illegal_transition_raises(incident_manager: IncidentManager):
    incident = incident_manager.create_from_webhook(_make_payload())
    with pytest.raises(InvalidStateTransition):
        # Cannot jump straight from TRIGGERED to RESOLVED.
        incident_manager.transition(incident.id, IncidentStatus.RESOLVED)


def test_transition_from_terminal_state_raises(incident_manager: IncidentManager):
    incident = incident_manager.create_from_webhook(_make_payload())
    incident_manager.transition(incident.id, IncidentStatus.ACKNOWLEDGED)
    incident_manager.transition(incident.id, IncidentStatus.INVESTIGATING)
    incident_manager.transition(incident.id, IncidentStatus.RESOLVED)
    incident_manager.transition(incident.id, IncidentStatus.CLOSED)

    with pytest.raises(InvalidStateTransition):
        incident_manager.transition(incident.id, IncidentStatus.RESOLVED)
