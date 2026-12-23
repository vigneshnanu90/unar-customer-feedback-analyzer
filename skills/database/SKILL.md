---
name: database
description: Model isolated PostgreSQL data and reversible schema migrations.
---

# Database

## Model ownership

For workspace tenancy model users, organizations and memberships with unique member pairs. Scope rows, foreign keys, unique constraints and search indexes by organization. For personal tenancy use an owner key. Model access to shared records explicitly. Never trust the client to authorize a scope.

## Isolation and evolution

Use SQLAlchemy models with typed IDs and UTC timestamps. Use PostgreSQL row-level security where appropriate with a restricted application role. Pass authenticated context within the transaction and test pooled connection reuse. Separate migration and runtime privileges. Use stable ordered pagination, bounded result sets and query-plan checks for hot paths.

Review Alembic diffs for accidental drops. Test an empty upgrade and an upgrade from the last released schema. Prefer additive changes, backfill and delayed removal for live systems. Test restoration on a disposable copy. Do not rely on cascading deletes for retention or billing history.

## Verification

Use two tenants and a revoked member. Check lists, details, joins, jobs, vector search and exports. Verify deleted file and embedding references disappear according to policy. Keep CI data separate from developer and production databases.

## Development tools

Use Supabase table, migration and advisor metadata. Keep migration execution in an isolated local test system. Never submit live SQL through the router. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
