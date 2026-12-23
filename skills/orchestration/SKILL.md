---
name: orchestration
description: Coordinate ready tasks, protect shared files and resume a PRP.
---

# Orchestration

## Plan the work

Read the computed task JSON. Compare the expected artifacts with existing files before editing. Assign exactly one owner per path. Reserve app entry points, root configuration, dependency locks and router registration for integration. Give the database agent exclusive ownership of the migration sequence. Run setup dependencies first if a foundation is missing. Treat task paths as default scopes and agree exceptions in the handoff.

## Schedule and recover

Run status. Assign independent ready tasks only within available capacity and user authorization. Include input hashes, acceptance examples, expected paths, permitted tools, prerequisites and a retry budget. Where true tool restrictions matter use separate host sandboxes. The scheduler tracks files, it cannot enforce tool or network boundaries.

Run focused checks and inspect the actual diff before recording files. Only the coordinator writes checkpoints. If a worker fails, retry transient faults within budget, preserve evidence, leave the task unrecorded and continue independent tasks. Avoid reissuing external actions. Follow resume-build after interruption. An output change invalidates dependent checks.

## Integrate

Wire contract-compatible routes and clients. Generate lockfiles once from reviewed manifests. Resolve conflicts with the named owner. Record integrated artifacts and independent QA and review handoffs before recording gate evidence.

## Development tools

Before dispatch, resolve eligible intents from the task map. The parent owns host discovery and tool calls. Check originating role, active run and target on every request. Include blocked actions, fallbacks and sanitized results in the handoff. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
