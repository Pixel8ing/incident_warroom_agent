"""Typed data contracts shared across the incident war room agent.

All cross-module data (webhook payloads, incident state, tool results) flows
through these Pydantic models so that validation happens once, at the
boundary, rather than being re-checked ad hoc throughout the codebase.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, HttpUrl


def _utcnow() -> datetime:
    """Timezone-aware replacement for the deprecated `datetime.utcnow`."""
    return datetime.now(timezone.utc)


class IncidentSeverity(str, Enum):
    """Severity levels used to drive escalation and paging behavior."""

    SEV1 = "SEV1"  # Full outage / critical business impact
    SEV2 = "SEV2"  # Major degradation, partial outage
    SEV3 = "SEV3"  # Minor degradation, limited impact
    SEV4 = "SEV4"  # Cosmetic / informational


class IncidentStatus(str, Enum):
    """Lifecycle states of an incident from detection to closure."""

    TRIGGERED = "triggered"
    ACKNOWLEDGED = "acknowledged"
    INVESTIGATING = "investigating"
    MITIGATED = "mitigated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class AlertSource(str, Enum):
    """Systems that can originate an incident-triggering event."""

    PAGERDUTY = "pagerduty"
    DATADOG = "datadog"
    GRAFANA = "grafana"
    MANUAL = "manual"
    GITHUB = "github"


class WebhookPayload(BaseModel):
    """Normalized shape of an inbound alert/webhook that creates an incident.

    Upstream providers (PagerDuty, Datadog, etc.) send differently shaped
    payloads; the trigger layer is responsible for mapping them into this
    normalized model before anything downstream sees them.
    """

    source: AlertSource
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = Field(default=None, max_length=5000)
    severity: IncidentSeverity = IncidentSeverity.SEV3
    service: str = Field(..., min_length=1)
    external_id: Optional[str] = Field(
        default=None, description="Provider-side identifier for de-duplication"
    )
    received_at: datetime = Field(default_factory=_utcnow)


class LogEntry(BaseModel):
    """A single normalized log line returned by a log fetching tool."""

    timestamp: datetime
    level: str
    service: str
    message: str
    metadata: dict = Field(default_factory=dict)


class GitHubCommitRef(BaseModel):
    """Minimal reference to a commit surfaced during incident investigation."""

    sha: str
    message: str
    author: str
    url: HttpUrl
    timestamp: datetime


class GitHubDeployRef(BaseModel):
    """Minimal reference to a deployment surfaced during incident investigation."""

    ref: str
    environment: str
    url: HttpUrl
    deployed_at: datetime


class Incident(BaseModel):
    """The canonical, mutable record of an in-progress or past incident.

    This is the single source of truth passed between agents/tools during
    the life of an incident, and is what gets persisted to storage.
    """

    id: str = Field(..., description="Internal unique incident identifier")
    title: str
    description: Optional[str] = None
    severity: IncidentSeverity
    status: IncidentStatus = IncidentStatus.TRIGGERED
    service: str
    source: AlertSource
    external_id: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    resolved_at: Optional[datetime] = None
    slack_channel_id: Optional[str] = None
    slack_thread_ts: Optional[str] = None
    related_commits: list[GitHubCommitRef] = Field(default_factory=list)
    related_deploys: list[GitHubDeployRef] = Field(default_factory=list)
    log_snippets: list[LogEntry] = Field(default_factory=list)
    timeline: list["IncidentTimelineEvent"] = Field(default_factory=list)


class IncidentTimelineEvent(BaseModel):
    """A single timestamped event in an incident's timeline.

    Used to reconstruct the sequence of actions/observations for the
    post-mortem report.
    """

    timestamp: datetime = Field(default_factory=_utcnow)
    actor: str = Field(..., description="'agent', 'human:<name>', or system name")
    action: str
    details: Optional[str] = None


class PostMortemReport(BaseModel):
    """Structured post-mortem output generated after incident resolution."""

    incident_id: str
    title: str
    severity: IncidentSeverity
    summary: str
    root_cause: Optional[str] = None
    impact: Optional[str] = None
    timeline: list[IncidentTimelineEvent] = Field(default_factory=list)
    related_commits: list[GitHubCommitRef] = Field(default_factory=list)
    action_items: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=_utcnow)


Incident.model_rebuild()
