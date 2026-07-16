# CLAUDE.md

This file provides guidance to Claude Code (and Claude Code Agent Teams) when working in this repository.

## Project: incident-warroom-agent

An AI-powered Incident War Room Agent. It ingests alerts (PagerDuty, Datadog, manual triggers) via a Flask
webhook, opens a Slack war room channel, coordinates a team of Claude Code agents (`.claude/agents/`) to
investigate logs and recent GitHub changes, drives the incident through a defined status lifecycle, and
produces a structured post-mortem report once resolved.

### Tech stack

- Python 3.12, managed with `uv` (see README for setup)
- Flask for the webhook trigger surface (`trigger/webhook.py`)
- Pydantic v2 for all cross-module data contracts (`core/models.py`) — validate at the boundary, not ad hoc
- Rich for structured console logging (`RichHandler` everywhere; no bare `print`)
- Slack MCP + GitHub MCP for agent-invoked actions; `core/slack_client.py` and `tools/github_helper.py`
  contain the equivalent direct-API paths used by non-agent code paths (Flask handlers, tests)

### Architecture (clean architecture boundaries)

- `trigger/` — inbound HTTP surface only. Normalizes provider payloads into `WebhookPayload` and calls into
  `core`. No business logic lives here.
- `core/` — domain logic and models. `models.py` (data), `incident.py` (state machine + orchestration),
  `storage.py` (persistence interface), `slack_client.py` / `report_generator.py` (integration + output).
  Must not import from `trigger/`.
- `tools/` — side-effecting integrations invoked by Claude Code agents (log fetching, read-only DB queries,
  GitHub lookups). Each tool validates/normalizes its output into `core.models` types before returning.
- `.claude/agents/` — agent role definitions (incident-commander, log-investigator, github-investigator,
  postmortem-writer). Each agent has a single responsibility and explicit guardrails; agents delegate rather
  than reaching into each other's tools directly.
- `postmortems/` — generated post-mortem output (JSON + markdown), one pair per incident.

### Conventions

- Every new module logs via `logging.getLogger(<module>)` configured with `RichHandler`, matching the
  pattern already in `core/incident.py` — don't introduce a second logging setup.
- All data crossing a module boundary must be a typed Pydantic model from `core/models.py`. Don't pass raw
  dicts between `core`, `tools`, and `trigger`.
- Incident status transitions must go through `IncidentManager.transition` — never mutate `incident.status`
  directly, since that bypasses the legal state machine in `core/incident.py`.
- Database access from `tools/db_query.py` is restricted to the named, whitelisted queries in
  `_ALLOWED_QUERIES`. Do not add raw/dynamic SQL execution.

---

## Behavioral guidelines

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

Tradeoff: These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding

Don't assume. Don't hide confusion. Surface tradeoffs.

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First

Minimum code that solves the problem. Nothing speculative.

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

Touch only what you must. Clean up only your own mess.

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution

Define success criteria. Loop until verified.

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.
