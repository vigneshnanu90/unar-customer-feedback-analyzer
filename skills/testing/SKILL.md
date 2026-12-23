---
name: testing
description: Test a generated application and collect independent release evidence.
---

# Testing

## Prepare

Turn acceptance IDs into checks before implementation. Use an isolated PostgreSQL service with ephemeral credentials and an explicit test URL. Verify the environment is disposable before setup. Apply real migrations and seed two principals. Use fake provider adapters by default.

## Run by profile

For the API install locked development dependencies, run Ruff and the configured type checker, then pytest with coverage for app and an initial 80% threshold. Test success, validation, access denial, cross-tenant operations, limits, cancellation, replay and schema consistency. Check actual response fields and effects. Coverage alone is insufficient.

For web profiles use npm ci, strict type checking, linting, Vitest in run mode, production build and Playwright journeys. Use Testing Library role queries, keyboard and error scenarios. Include visual comparisons and manual accessibility checks. Isolate browser state between tests.

For AI add the ai-evaluation skill. For payments test signature handling and concurrent replay. For each profile build its containers and probe configured readiness and live URLs with a deadline. Record commands, exit codes and artifacts. Do not use production data.

## Template checks

Run python -m unittest discover -s tests/template -v from the repository root. These tests cover planning and checkpoints. Generated product tests must be executed separately.

## Development tools

Use the quality task for scoped Playwright checks and approved Sentry regression review. Redact screenshots and distinguish fallback fixtures from live evidence. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
