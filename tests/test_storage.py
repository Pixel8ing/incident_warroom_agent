"""Tests for the file-backed persistence layer in core.storage."""

from __future__ import annotations

import pytest

from core.models import AlertSource, Incident, IncidentSeverity, IncidentStatus
from core.storage import IncidentNotFoundError, IncidentStorage


def _make_incident(incident_id: str = "abc-123") -> Incident:
    return Incident(
        id=incident_id,
        title="Checkout service 500s spiking",
        severity=IncidentSeverity.SEV1,
        service="checkout",
        source=AlertSource.PAGERDUTY,
    )


def test_save_and_get_roundtrip(storage: IncidentStorage):
    incident = _make_incident()
    storage.save(incident)

    fetched = storage.get(incident.id)
    assert fetched.id == incident.id
    assert fetched.title == incident.title
    assert fetched.status == IncidentStatus.TRIGGERED


def test_get_missing_incident_raises(storage: IncidentStorage):
    with pytest.raises(IncidentNotFoundError):
        storage.get("does-not-exist")


def test_list_all_returns_saved_incidents(storage: IncidentStorage):
    storage.save(_make_incident("id-1"))
    storage.save(_make_incident("id-2"))

    incidents = storage.list_all()
    assert {i.id for i in incidents} == {"id-1", "id-2"}


def test_delete_removes_incident(storage: IncidentStorage):
    incident = _make_incident()
    storage.save(incident)
    storage.delete(incident.id)

    with pytest.raises(IncidentNotFoundError):
        storage.get(incident.id)
