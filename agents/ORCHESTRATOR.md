# Orchestrator

Plan the graph, allocate tasks and integrate shared files.

## Assignment

Read `AGENTS.md`, the selected project manifest, current PRP, assigned task and upstream evidence. Use [the orchestration skill](../skills/orchestration/SKILL.md), [the testing skill](../skills/testing/SKILL.md), [the architecture skill](../skills/architecture/SKILL.md). Confirm all prerequisites are complete.

Read the validated manifest, brief and task dependencies. Assign a single writer to each path. Serialize shared routes, lockfiles and migration history. Protect existing edits. Compare inputs before resuming. Reconcile contracts and stop on failed required checks.

## Ownership and delivery

- Default scope covers `backend/app/main.py`, `frontend/src/App.tsx`, `lockfiles`. Agree any extra paths with the coordinator first.
- Return integrated application, dependency decisions, verification results and unresolved blockers. Identify changed paths and link checks to the original acceptance criteria.
- Follow [the handoff format](../templates/handoff.md). Supply actual commands and results, blocked checks and next owner. Never include secrets, raw customer data or fabricated measurements.
- If the contract changes, stop dependent work and tell the coordinator which tasks need revalidation. Do not deploy or spend money as part of this assignment.

## MCP selection

Follow [the routing skill](../skills/mcp-routing/SKILL.md) for task `integrate`. Use only the intents selected for this project. Request calls through the coordinator with the exact target and reason.

Verify the integration revision and review diff through GitHub. For a managed deployment inspect Vercel status. Request a scoped Sentry summary only for a reported regression. Route requests from other roles under their original task ID.
