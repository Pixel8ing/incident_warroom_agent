# incident-warroom-agent

An AI-powered Incident War Room Agent. Ingests alerts, opens a Slack war room, coordinates a team of
Claude Code agents to investigate logs and recent GitHub changes, drives the incident lifecycle, and
generates a structured post-mortem report once resolved.

## Architecture

```
incident-warroom-agent/
│
├── .claude/agents/        # Claude Code Agent Team role definitions
├── trigger/webhook.py     # Flask webhook entry point (inbound alerts)
├── tools/                 # Agent-invoked integrations (logs, DB, GitHub)
├── core/                  # Domain logic: models, incident state machine, storage, Slack, reports
├── postmortems/           # Generated post-mortem output (JSON + markdown)
├── tests/                 # Test suite
├── .mcp.json              # Slack MCP + GitHub MCP server configuration
└── CLAUDE.md              # Guidance for Claude Code working in this repo
```

See [CLAUDE.md](CLAUDE.md) for the full architectural breakdown and coding conventions.

## Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/) package manager
- A Slack app with a bot token (`SLACK_BOT_TOKEN`)
- A GitHub personal access token (`GITHUB_TOKEN`)

## Setup

```bash
# Install dependencies into a managed virtual environment
uv venv --python 3.12
uv pip install -r requirements.txt

# Configure secrets
cp .env.example .env
# then edit .env with real tokens/URLs
```

## Running the webhook trigger

```bash
uv run python -m trigger.webhook
```

The service listens on `PORT` (default `5000`) and exposes:

- `GET /health` — liveness probe
- `POST /webhook/pagerduty` — PagerDuty alert ingestion
- `POST /webhook/manual` — manually trigger an incident (drills/testing)

Both webhook routes require an `X-Webhook-Secret` header matching `WEBHOOK_SHARED_SECRET` when that
environment variable is set.

## Running the agent team

Claude Code agent roles are defined in `.claude/agents/`:

- `incident-commander` — coordinates the incident end-to-end
- `log-investigator` — fetches and analyzes logs
- `github-investigator` — correlates the incident with recent commits/deploys
- `postmortem-writer` — writes the structured post-mortem report

Invoke Claude Code from the repository root; it will pick up `.claude/agents/` and `.mcp.json` automatically.

## Running tests

```bash
uv run pytest
```

## Post-mortems

Generated reports are written to `postmortems/<incident_id>.json` and `postmortems/<incident_id>.md`.
