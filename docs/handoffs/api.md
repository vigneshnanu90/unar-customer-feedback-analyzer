# Task handoff — api

- Run `f1a8e542aa661ae6`, task `api`, role backend (sequential, main session), 2026-12-22, acceptance AC-1, AC-2, AC-3, AC-4, AC-5 (+ isolation)
- Inputs: `docs/handoffs/data.md`, `docs/handoffs/ai.md`, `contracts/api.md`
- Scope `backend/app/services/`, `backend/app/routers/`, `backend/app/auth/`. Agreed extra paths: `backend/app/schemas/`, `backend/app/errors.py`, `backend/app/worker.py`, API tests in `backend/tests/`, synthetic fixtures in `samples/`. `backend/app/main.py` (entry point) was written to run tests and is recorded by `integrate`.

## Implementation

- Routes exactly as `contracts/api.md` (`/api/v1`, plus `/health/live`, `/health/ready`). Typed error envelope with request ID; row-numbered CSV details.
- **Uploads** (`csv_validation.py`, `uploads.py`): utf-8-sig, quoted commas/newlines, Tamil, header case-insensitive, spreadsheet row numbers, per-row reason codes, duplicates reference the first row, 2 MB / 2000-row limits, zero valid rows → `rejected` and `empty_upload` on start.
- **Analyses** (`analyses.py`): `202` + job; idempotency by `Idempotency-Key` (409 if reused for another upload) and by upload; race-safe via unique constraints; retry resets only failed rows; delete marks cancelled then purges explicitly; history paginated.
- **Worker** (`processing.py`, `app/worker.py`): claims ≤ 20 rows per batch (`FOR UPDATE SKIP LOCKED` on PostgreSQL + optimistic conditional update everywhere), 120 s lease, expired leases are resumed, every row checkpointed in its own commit, the job's existence and workspace are re-checked before each write (deletion discards in-flight results), terminal status completed / partial / failed. Hourly retention purge.
- **Reviews** (`reviews.py`): AND-combined filters with OR within a filter, search over text/ID/summary, urgency-first ordering, resolve/reopen never touches urgency (extra fields rejected by schema), export = BOM + CRLF + QUOTE_ALL + apostrophe-prefixed formula cells.
- **Metrics** (`metrics.py`, `dashboard.py`, `reports.py`): pandas only; labelled denominators (analysed vs uploaded); failed rows reported separately; weeks Monday–Sunday (calendar dates in India time); report numbers recomputed on every request, chain 2 prose cached by a fingerprint of its inputs (triage does not cause a new model call; failures are not cached); theme counts = distinct validated IDs, shares over pandas denominators.
- **Demo** (`POST /demo`): loads `samples/unar-synthetic-200.csv`, always fixture provider, `is_demo` and `mode=demo` labels, export filename `unar-demo-fixture-*.csv`.

## Tests

Working directory `backend/`:

```
.venv/Scripts/python -m pytest tests -q                                   → 73 passed (SQLite, 75 s)
UNAR_TEST_DATABASE_URL=postgresql+psycopg://unar:unar@localhost:55432/unar_test \
  .venv/Scripts/python -m pytest tests -q                                 → 73 passed (PostgreSQL 16, 87 s)
```

New in this task (43 tests): `test_uploads.py` (9), `test_analyses.py` (13: 202/idempotency/conflict, reconciled progress + refresh, 500 rows no duplicates, crash + lease resume, 429 → needs_review → retry failed only, timeout, retry conflicts, delete purge, delete mid-classification, demo labelling, history, live provider 503), `test_reviews.py` (6), `test_dashboard_reports.py` (9: empty/partial/complete reconciliation, date filter, every report number recomputed from the table, references and ordering, digits in prose, default week, non-Monday, insufficient data, prose cache vs fresh numbers, AI failure), `test_isolation.py` (6: 13 foreign operations → 404, no-session → 401 everywhere, forged/revoked/expired sessions, independent processing, httpOnly cookie).

## Unverified / risks

- Throughput under true multi-process workers measured only by the SKIP LOCKED path in tests (single process). Lease length (120 s) assumes ≤ 30 s × 3 attempts per row with 5-way concurrency per batch; revisit for live latency.
- No rate limiting on the API itself (local MVP).

## Development tools used

Local only. No MCP calls, no model calls.

## Update 2026-12-23 (quality pass, lint/type only)

Ruff (project `backend/ruff.toml`) and mypy were introduced in `quality`. Changes in this task's files are mechanical: import order, `datetime.UTC`, removed unused `noqa`, a loop-variable binding in a lambda, a variable rename to avoid type shadowing, `model_validate` for keyword-derived Literal fields, and `type: ignore[attr-defined]` on DML `rowcount`. No behaviour change: backend suite 77 passed on PostgreSQL 16 with 93% coverage afterwards.

## Update 2026-12-23

`services/reports.py` logs the error code (never review text) when weekly insights are unavailable.
