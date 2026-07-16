"""Persistence layer for incidents and post-mortem reports.

Ships with a simple JSON-file-backed implementation suitable for a single
instance / local development. The `IncidentStorage` interface is deliberately
narrow so it can be swapped for a real database (Postgres, DynamoDB, etc.)
in production without touching `core.incident` or the trigger/report layers.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from rich.logging import RichHandler

from core.models import Incident, PostMortemReport

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("storage")


class IncidentNotFoundError(KeyError):
    """Raised when an incident lookup fails."""


class IncidentStorage:
    """JSON-file-backed store for Incident records.

    NOTE: production deployments should replace this with a real database
    client behind the same interface (get/save/list/delete). A lock guards
    concurrent writes from Flask's threaded dev server; it is not a
    substitute for real transactional storage under multi-process load.
    """

    def __init__(self, data_dir: str | Path = "data/incidents") -> None:
        self._data_dir = Path(data_dir)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path_for(self, incident_id: str) -> Path:
        return self._data_dir / f"{incident_id}.json"

    def save(self, incident: Incident) -> None:
        """Persist (create or update) an incident record."""
        with self._lock:
            path = self._path_for(incident.id)
            path.write_text(incident.model_dump_json(indent=2), encoding="utf-8")
        logger.debug("Saved incident %s to %s", incident.id, path)

    def get(self, incident_id: str) -> Incident:
        """Fetch an incident by id.

        Raises:
            IncidentNotFoundError: If no record exists for the given id.
        """
        path = self._path_for(incident_id)
        if not path.exists():
            raise IncidentNotFoundError(f"No incident found with id={incident_id}")
        return Incident.model_validate_json(path.read_text(encoding="utf-8"))

    def list_all(self) -> list[Incident]:
        """Return all persisted incidents, most recently created first."""
        incidents = [
            Incident.model_validate_json(p.read_text(encoding="utf-8"))
            for p in self._data_dir.glob("*.json")
        ]
        return sorted(incidents, key=lambda i: i.created_at, reverse=True)

    def delete(self, incident_id: str) -> None:
        """Remove an incident record. No-op if it doesn't exist."""
        path = self._path_for(incident_id)
        path.unlink(missing_ok=True)


class PostMortemStorage:
    """Filesystem store for generated post-mortem reports (markdown + JSON)."""

    def __init__(self, output_dir: str | Path = "postmortems") -> None:
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def save_json(self, report: PostMortemReport) -> Path:
        """Persist the structured report as JSON for programmatic access."""
        path = self._output_dir / f"{report.incident_id}.json"
        path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        logger.info("Saved post-mortem JSON for incident %s to %s", report.incident_id, path)
        return path

    def save_markdown(self, incident_id: str, markdown: str) -> Path:
        """Persist the human-readable rendered markdown report."""
        path = self._output_dir / f"{incident_id}.md"
        path.write_text(markdown, encoding="utf-8")
        logger.info("Saved post-mortem markdown for incident %s to %s", incident_id, path)
        return path
