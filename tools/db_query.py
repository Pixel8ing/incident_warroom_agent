"""Read-only database query tool for incident investigation.

Provides a constrained, parameterized query interface so Claude Code agents
can pull supporting data (e.g. error counts, recent write volumes) during
an investigation without being able to execute arbitrary SQL.
"""

from __future__ import annotations

import logging
import os

import psycopg2
import psycopg2.extras
from rich.logging import RichHandler

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("db_query")

# Named, pre-approved read-only queries. Deliberately NOT accepting raw SQL
# from callers (including agents) to prevent injection and destructive
# operations against production databases.
_ALLOWED_QUERIES: dict[str, str] = {
    "recent_error_count": (
        "SELECT count(*) AS error_count FROM application_logs "
        "WHERE service = %(service)s AND level = 'ERROR' "
        "AND created_at > now() - interval '30 minutes'"
    ),
    "recent_deploys": (
        "SELECT ref, environment, deployed_at FROM deployments "
        "WHERE service = %(service)s ORDER BY deployed_at DESC LIMIT 5"
    ),
    "active_incident_count": (
        "SELECT count(*) AS active_count FROM incidents "
        "WHERE service = %(service)s AND status NOT IN ('resolved', 'closed')"
    ),
}


class DBQueryError(Exception):
    """Raised when a query name is not whitelisted or execution fails."""


def run_named_query(query_name: str, service: str) -> list[dict]:
    """Execute a whitelisted, parameterized read-only query.

    Args:
        query_name: Key into `_ALLOWED_QUERIES`. Arbitrary SQL is rejected.
        service: Service name to scope the query to.

    Returns:
        List of result rows as plain dicts.

    Raises:
        DBQueryError: If the query name is unknown or the query fails.
    """
    if query_name not in _ALLOWED_QUERIES:
        raise DBQueryError(f"Unknown query '{query_name}'. Allowed: {list(_ALLOWED_QUERIES)}")

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        logger.warning("DATABASE_URL not configured; returning no rows for query=%s", query_name)
        return []

    try:
        with psycopg2.connect(dsn) as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(_ALLOWED_QUERIES[query_name], {"service": service})
                rows = [dict(row) for row in cur.fetchall()]
    except psycopg2.Error as exc:
        logger.exception("Query '%s' failed for service=%s", query_name, service)
        raise DBQueryError(f"Query execution failed: {exc}") from exc

    logger.info("Query '%s' for service=%s returned %d rows", query_name, service, len(rows))
    return rows
