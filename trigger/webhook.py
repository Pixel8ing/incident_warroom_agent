"""Flask webhook entry point for the incident war room agent.

Receives inbound alerts (PagerDuty, Datadog, Grafana, manual triggers),
normalizes them into a `WebhookPayload`, creates the incident record, and
spins up the Slack war room channel. This is the only network-facing
surface of the service; all business logic lives in `core`.
"""

from __future__ import annotations

import logging
import os

from flask import Flask, jsonify, request
from pydantic import ValidationError
from rich.logging import RichHandler

from core.incident import IncidentManager
from core.models import AlertSource, IncidentSeverity, WebhookPayload
from core.slack_client import SlackClientError, SlackWarRoomClient
from core.storage import IncidentStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("webhook")

app = Flask(__name__)

# Module-level singletons. For a multi-worker production deployment, swap
# IncidentStorage for a shared database-backed implementation so all
# workers see consistent incident state.
_storage = IncidentStorage()
_incident_manager = IncidentManager(_storage)

# Per-provider secret shared between the alert source and this service,
# used to reject spoofed webhook calls. Required in production.
_WEBHOOK_SHARED_SECRET = os.environ.get("WEBHOOK_SHARED_SECRET")


def _normalize_pagerduty_payload(raw: dict) -> WebhookPayload:
    """Map a PagerDuty webhook payload into the normalized WebhookPayload."""
    incident = raw.get("incident", {})
    severity_map = {"critical": IncidentSeverity.SEV1, "high": IncidentSeverity.SEV2, "low": IncidentSeverity.SEV4}
    return WebhookPayload(
        source=AlertSource.PAGERDUTY,
        title=incident.get("title", "Untitled PagerDuty incident"),
        description=incident.get("description"),
        severity=severity_map.get(incident.get("urgency"), IncidentSeverity.SEV3),
        service=incident.get("service", {}).get("summary", "unknown"),
        external_id=incident.get("id"),
    )


def _normalize_generic_payload(raw: dict) -> WebhookPayload:
    """Validate a manually-triggered or already-normalized payload directly."""
    return WebhookPayload(**raw)


@app.route("/health", methods=["GET"])
def health() -> tuple:
    """Liveness probe endpoint."""
    return jsonify({"status": "ok"}), 200


@app.route("/webhook/pagerduty", methods=["POST"])
def pagerduty_webhook() -> tuple:
    """Ingest a PagerDuty alert and open an incident war room."""
    if _WEBHOOK_SHARED_SECRET and request.headers.get("X-Webhook-Secret") != _WEBHOOK_SHARED_SECRET:
        logger.warning("Rejected PagerDuty webhook with invalid shared secret")
        return jsonify({"error": "unauthorized"}), 401

    raw = request.get_json(silent=True) or {}
    try:
        payload = _normalize_pagerduty_payload(raw)
    except ValidationError as exc:
        logger.warning("Invalid PagerDuty payload: %s", exc)
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    return _handle_incident_payload(payload)


@app.route("/webhook/manual", methods=["POST"])
def manual_webhook() -> tuple:
    """Manually trigger an incident (used for drills / testing)."""
    if _WEBHOOK_SHARED_SECRET and request.headers.get("X-Webhook-Secret") != _WEBHOOK_SHARED_SECRET:
        logger.warning("Rejected manual webhook with invalid shared secret")
        return jsonify({"error": "unauthorized"}), 401

    raw = request.get_json(silent=True) or {}
    try:
        payload = _normalize_generic_payload(raw)
    except ValidationError as exc:
        logger.warning("Invalid manual trigger payload: %s", exc)
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    return _handle_incident_payload(payload)


def _handle_incident_payload(payload: WebhookPayload) -> tuple:
    """Shared incident-creation path for all webhook entry points."""
    incident = _incident_manager.create_from_webhook(payload)

    try:
        slack_client = SlackWarRoomClient()
        channel_id = slack_client.create_war_room_channel(incident)
        _incident_manager.link_slack_thread(incident.id, channel_id, thread_ts="")
    except (SlackClientError, ValueError):
        # Incident creation must succeed even if Slack notification fails;
        # log loudly so on-call can be paged through a secondary channel.
        logger.exception("Slack war room creation failed for incident %s", incident.id)

    logger.info("Incident %s created and accepted for service=%s", incident.id, incident.service)
    return jsonify({"incident_id": incident.id, "status": incident.status.value}), 201


if __name__ == "__main__":
    # Debug mode must be disabled in production; use a WSGI server
    # (gunicorn/uwsgi) fronting this app rather than the Flask dev server.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
