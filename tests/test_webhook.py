"""Tests for the Flask webhook trigger surface in trigger.webhook."""

from __future__ import annotations

import pytest

from core.incident import IncidentManager
from core.storage import IncidentStorage
from trigger import webhook


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Flask test client wired to isolated, temp-backed incident storage."""
    test_storage = IncidentStorage(data_dir=tmp_path / "incidents")
    monkeypatch.setattr(webhook, "_storage", test_storage)
    monkeypatch.setattr(webhook, "_incident_manager", IncidentManager(test_storage))
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)
    monkeypatch.delenv("WEBHOOK_SHARED_SECRET", raising=False)
    monkeypatch.setattr(webhook, "_WEBHOOK_SHARED_SECRET", None)

    webhook.app.config.update(TESTING=True)
    with webhook.app.test_client() as test_client:
        yield test_client


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_manual_webhook_creates_incident(client):
    response = client.post(
        "/webhook/manual",
        json={
            "source": "manual",
            "title": "Payments API returning 500s",
            "severity": "SEV2",
            "service": "payments",
        },
    )
    assert response.status_code == 201
    body = response.get_json()
    assert "incident_id" in body
    assert body["status"] == "triggered"


def test_manual_webhook_rejects_invalid_payload(client):
    response = client.post("/webhook/manual", json={"source": "manual"})
    assert response.status_code == 400


def test_pagerduty_webhook_normalizes_payload(client):
    response = client.post(
        "/webhook/pagerduty",
        json={
            "incident": {
                "id": "PD123",
                "title": "High latency on checkout",
                "urgency": "critical",
                "service": {"summary": "checkout"},
            }
        },
    )
    assert response.status_code == 201


def test_webhook_rejects_bad_shared_secret(client, monkeypatch):
    monkeypatch.setattr(webhook, "_WEBHOOK_SHARED_SECRET", "expected-secret")
    response = client.post(
        "/webhook/manual",
        json={"source": "manual", "title": "x", "service": "y"},
        headers={"X-Webhook-Secret": "wrong-secret"},
    )
    assert response.status_code == 401
