"""GitHub integration tool for incident investigation.

Surfaces recent commits and deployments relevant to a service so that
agents can correlate an incident's onset with a recent code change. In
production this should be routed through the GitHub MCP server; the direct
REST calls here mirror the same data shape for local development/testing.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime

import requests
from rich.logging import RichHandler

from core.models import GitHubCommitRef, GitHubDeployRef

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("github_helper")

GITHUB_API_BASE = "https://api.github.com"
DEFAULT_COMMIT_LIMIT = 10


class GitHubHelperError(Exception):
    """Raised when a GitHub API request fails."""


def _auth_headers() -> dict:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GitHubHelperError("GITHUB_TOKEN is not set; cannot query GitHub")
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}


def get_recent_commits(repo: str, branch: str = "main", limit: int = DEFAULT_COMMIT_LIMIT) -> list[GitHubCommitRef]:
    """Fetch recent commits on a branch to correlate with incident onset.

    Args:
        repo: Repository in "owner/name" form.
        branch: Branch to inspect.
        limit: Max number of commits to return.

    Returns:
        List of normalized commit references, newest first.
    """
    try:
        response = requests.get(
            f"{GITHUB_API_BASE}/repos/{repo}/commits",
            params={"sha": branch, "per_page": limit},
            headers=_auth_headers(),
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Failed to fetch commits for repo=%s branch=%s", repo, branch)
        raise GitHubHelperError(f"GitHub commits request failed: {exc}") from exc

    commits = [
        GitHubCommitRef(
            sha=c["sha"],
            message=c["commit"]["message"].splitlines()[0],
            author=c["commit"]["author"]["name"],
            url=c["html_url"],
            timestamp=datetime.fromisoformat(c["commit"]["author"]["date"].replace("Z", "+00:00")),
        )
        for c in response.json()
    ]
    logger.info("Fetched %d recent commits for repo=%s branch=%s", len(commits), repo, branch)
    return commits


def get_recent_deployments(repo: str, environment: str = "production", limit: int = 5) -> list[GitHubDeployRef]:
    """Fetch recent deployments for a repo/environment.

    Args:
        repo: Repository in "owner/name" form.
        environment: Deployment environment to filter by.
        limit: Max number of deployments to return.

    Returns:
        List of normalized deployment references, newest first.
    """
    try:
        response = requests.get(
            f"{GITHUB_API_BASE}/repos/{repo}/deployments",
            params={"environment": environment, "per_page": limit},
            headers=_auth_headers(),
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Failed to fetch deployments for repo=%s environment=%s", repo, environment)
        raise GitHubHelperError(f"GitHub deployments request failed: {exc}") from exc

    deploys = [
        GitHubDeployRef(
            ref=d["ref"],
            environment=d["environment"],
            url=d["url"],
            deployed_at=datetime.fromisoformat(d["created_at"].replace("Z", "+00:00")),
        )
        for d in response.json()
    ]
    logger.info("Fetched %d recent deployments for repo=%s environment=%s", len(deploys), repo, environment)
    return deploys


def open_incident_issue(repo: str, title: str, body: str, labels: list[str] | None = None) -> str:
    """Open a GitHub issue to track an incident's remediation follow-ups.

    Args:
        repo: Repository in "owner/name" form.
        title: Issue title.
        body: Issue body (markdown).
        labels: Optional labels to apply.

    Returns:
        The URL of the created issue.
    """
    try:
        response = requests.post(
            f"{GITHUB_API_BASE}/repos/{repo}/issues",
            json={"title": title, "body": body, "labels": labels or ["incident"]},
            headers=_auth_headers(),
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Failed to open GitHub issue for repo=%s", repo)
        raise GitHubHelperError(f"GitHub issue creation failed: {exc}") from exc

    issue_url = response.json()["html_url"]
    logger.info("Opened GitHub issue %s for repo=%s", issue_url, repo)
    return issue_url
