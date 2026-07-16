"""Tests for the typed Pydantic data contracts in core.models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from core.models import AlertSource, IncidentSeverity, WebhookPayload


def test_webhook_payload_defaults_to_sev3():
    payload = WebhookPayload(source=AlertSource.MANUAL, title="Test alert", service="checkout")
    assert payload.severity == IncidentSeverity.SEV3


def test_webhook_payload_requires_title():
    with pytest.raises(ValidationError):
        WebhookPayload(source=AlertSource.MANUAL, title="", service="checkout")


def test_webhook_payload_requires_service():
    with pytest.raises(ValidationError):
        WebhookPayload(source=AlertSource.MANUAL, title="Test alert")
