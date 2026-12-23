---
name: deployment
description: Build reproducible containers and prepare a staged deployment with recovery.
---

# Deployment

## Build

Generate a product-specific workflow separate from template CI. Pin runtime and dependency versions. Install a locked Python dev environment and provision PostgreSQL with matching connection settings and readiness conditions before API tests. For web profiles install Node and run npm ci against the lockfile. Skip unused services for API profiles.

Use multi-stage images with non-root runtime users, limited permissions, explicit health checks and no secrets in layers. Use development environment examples with names only. Proxy /api to the API service under the same origin. Derive published ports and probes from the same configuration. Include a separate migration job. Never run migrations in every API replica.

## Verify and release

Run docker compose config, build and isolated smoke tests. Poll /health/live and /health/ready with bounded timeouts. Verify the configured web root if enabled. Clean up only resources created for this test. Scan dependencies and images, capture build identifiers and promote the same reviewed digest.

Follow templates/runbook.md. Require environment authorization, proven backups, rollback and incident contacts. Use staged rollout and error thresholds. Stop rollout on regressions. Do not automatically deploy from the template workflow.

## Development tools

Use Vercel status checks during implementation. Production or preview deployment and rollback require a separate release request, completed evidence and a fresh decision on exact effects. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
