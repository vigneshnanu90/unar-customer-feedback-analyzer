# Task handoff — data

- Run `f1a8e542aa661ae6`, task `data`, role database (sequential, main session), 2026-12-22, acceptance AC-2 (unique result per batch/review), AC-3 (isolation), retention
- Inputs: `docs/handoffs/architecture.md`, `contracts/api.md` (Data section)
- Scope `backend/app/models/`, `backend/alembic/`. Agreed extra paths (foundation, no other owner): `backend/app/db.py`, `backend/app/services/retention.py`, `backend/alembic.ini`, `backend/tests/test_data_models.py`. `backend/app/config.py`, `backend/tests/conftest.py` and the Python lockfile are recorded by `integrate` (shared files).
- Changed: `backend/app/models/__init__.py`, `backend/alembic/env.py`, `backend/alembic/script.py.mako`, `backend/alembic/versions/0001_initial.py`, `backend/alembic.ini`, `backend/app/db.py`, `backend/app/services/retention.py`, `backend/tests/test_data_models.py`.

## Decisions

- Tenancy: `workspaces` + `sessions` (a session is the membership credential; `revoked_at` supports revocation). Every child table stores `workspace_id`; purge helpers always filter by it.
- Keys: `uq_review_results_analysis_review (analysis_id, review_id)` enforces one result per batch and review; `analyses.upload_id` unique (one job per upload); `uq_analyses_workspace_idem (workspace_id, idempotency_key)`.
- Indexes for hot paths: `(analysis_id, state)` for worker claims and status counts, `(analysis_id, urgency)` for the HIGH inbox, `(workspace_id, created_at)` for history.
- Retention: `purge_expired` deletes uploads (and their analyses, results, reports) older than 30 days and expired sessions, deleting children explicitly; FK `ON DELETE CASCADE` is only a safety net.
- Portable types (String UUIDs, JSON) so tests run on SQLite and PostgreSQL. No PostgreSQL RLS in the MVP (single application role); isolation is enforced in every query and tested with two workspaces.

## Tests

Working directory `backend/`:

```
.venv/Scripts/python -m pytest tests/test_data_models.py -q                       → 5 passed (SQLite)
UNAR_TEST_DATABASE_URL=postgresql+psycopg://unar:unar@localhost:55432/unar_test \
  .venv/Scripts/python -m pytest tests/test_data_models.py -q                     → 5 passed (PostgreSQL 16, disposable container unar-test-pg)
```

Covers: empty upgrade → models parity via Alembic `compare_metadata` (no diff) → downgrade to base; unique result per batch/review; one analysis per upload and workspace-scoped idempotency keys; workspace-scoped purge (B cannot purge A); 30-day retention purge of batches and expired sessions.

## Unverified / risks

Backup and restore drill not performed (no persistent environment). Restricted application role and RLS deferred (owner decision before real data). Next owners: backend (api), ai.

## Development tools used

Local only. No Supabase/MCP calls. Docker used locally for a disposable PostgreSQL test container.

## Update 2026-12-23 (quality pass, lint/type only)

Ruff (project `backend/ruff.toml`) and mypy were introduced in `quality`. Changes in this task's files are mechanical: import order, `datetime.UTC`, removed unused `noqa`, a loop-variable binding in a lambda, a variable rename to avoid type shadowing, `model_validate` for keyword-derived Literal fields, and `type: ignore[attr-defined]` on DML `rowcount`. No behaviour change: backend suite 77 passed on PostgreSQL 16 with 93% coverage afterwards.
