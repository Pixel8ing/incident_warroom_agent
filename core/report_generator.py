"""Post-mortem report generation.

Builds a structured `PostMortemReport` from a resolved `Incident` and renders
it to markdown. The actual root-cause synthesis is expected to be produced
by a Claude Code agent (see `.claude/agents/`) and passed in as `root_cause`
and `action_items`; this module is responsible for deterministic assembly
and rendering, not for the analysis itself.
"""

from __future__ import annotations

import logging

from rich.logging import RichHandler

from core.models import Incident, PostMortemReport
from core.storage import PostMortemStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("report_generator")


class ReportGenerator:
    """Assembles and persists post-mortem reports for resolved incidents."""

    def __init__(self, storage: PostMortemStorage) -> None:
        self._storage = storage

    def build_report(
        self,
        incident: Incident,
        summary: str,
        root_cause: str | None = None,
        impact: str | None = None,
        action_items: list[str] | None = None,
    ) -> PostMortemReport:
        """Construct a structured post-mortem report from incident data.

        Args:
            incident: The resolved (or closed) incident to report on.
            summary: Short human-readable summary of what happened.
            root_cause: Root cause analysis text, typically agent-generated.
            impact: Description of user/business impact.
            action_items: Follow-up remediation items.

        Returns:
            The assembled PostMortemReport (not yet persisted).
        """
        report = PostMortemReport(
            incident_id=incident.id,
            title=incident.title,
            severity=incident.severity,
            summary=summary,
            root_cause=root_cause,
            impact=impact,
            timeline=incident.timeline,
            related_commits=incident.related_commits,
            action_items=action_items or [],
        )
        logger.info("Built post-mortem report for incident %s", incident.id)
        return report

    def render_markdown(self, report: PostMortemReport) -> str:
        """Render a PostMortemReport as a markdown document."""
        lines = [
            f"# Post-Mortem: {report.title}",
            "",
            f"- **Incident ID:** `{report.incident_id}`",
            f"- **Severity:** {report.severity.value}",
            f"- **Generated:** {report.generated_at.isoformat()}",
            "",
            "## Summary",
            report.summary,
            "",
        ]

        if report.impact:
            lines += ["## Impact", report.impact, ""]

        if report.root_cause:
            lines += ["## Root Cause", report.root_cause, ""]

        if report.timeline:
            lines += ["## Timeline", ""]
            for event in report.timeline:
                lines.append(f"- `{event.timestamp.isoformat()}` **{event.actor}** — {event.action}"
                             + (f": {event.details}" if event.details else ""))
            lines.append("")

        if report.related_commits:
            lines += ["## Related Commits", ""]
            for commit in report.related_commits:
                lines.append(f"- [`{commit.sha[:7]}`]({commit.url}) {commit.message} ({commit.author})")
            lines.append("")

        if report.action_items:
            lines += ["## Action Items", ""]
            for item in report.action_items:
                lines.append(f"- [ ] {item}")
            lines.append("")

        return "\n".join(lines)

    def generate_and_persist(
        self,
        incident: Incident,
        summary: str,
        root_cause: str | None = None,
        impact: str | None = None,
        action_items: list[str] | None = None,
    ) -> PostMortemReport:
        """Build, render, and persist a full post-mortem report."""
        report = self.build_report(incident, summary, root_cause, impact, action_items)
        self._storage.save_json(report)
        markdown = self.render_markdown(report)
        self._storage.save_markdown(incident.id, markdown)
        return report
