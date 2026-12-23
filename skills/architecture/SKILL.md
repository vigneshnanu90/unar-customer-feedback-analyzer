---
name: architecture
description: Scaffold the selected application profile and freeze testable contracts.
---

# Architecture

## Select the foundation

Use the resolved catalog entry. For FastAPI create backend/app with config, database, auth, models, schemas, routers, services and tests. Add Alembic migrations. For a browser profile add frontend/src with typed API client, routes, features and components using React, Vite and strict TypeScript. An API profile has no frontend install, screens, scene or browser test tasks. Add workers only for documented asynchronous jobs.

Resolve a compatible supported Python and Node version from official release information. Record versions in the project. Generate a locked Python environment and npm lockfile. Never scaffold over an existing application. Create a fresh skeleton in an empty directory and merge deliberately when necessary. Allow specialized roles to author independent modules against contracts before integration.

## Freeze contracts

Follow templates/contracts.md. Define /api/v1 resources once in OpenAPI including auth, request and response types, status codes, stable errors, request ID, pagination, cancellation and replay. Generate TypeScript clients and examples. Keep /health/live and /health/ready outside the versioned business routes. Specify normalized event IDs and ownership.

Define organization, membership and module boundaries. Keep AI behind a typed service and adapters. Select storage, queues and caches only for measured needs. Prove the first vertical slice with its contract tests before expanding features.

## Development tools

Use approved GitHub revisions and integration schemas to resolve interfaces. Never propagate development MCP connections into customer workflows. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
