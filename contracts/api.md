# Unar API contract v1

Base path `/api/v1`. JSON unless stated. The machine-readable schema is generated from the FastAPI app into `contracts/openapi.json` (`python backend/scripts/export_openapi.py`) and compiled into the typed client `frontend/src/api/schema.ts`. This document is the source of intent; the OpenAPI file is the source of shape.

## Conventions

- **Credentials**: httpOnly cookie `unar_session` (SameSite=Lax), created by `POST /sessions`. Every other `/api/v1` route requires it. Missing or unknown session → `401 unauthenticated`.
- **Tenancy**: every resource belongs to one workspace. A foreign ID is indistinguishable from a missing one → `404 not_found`. No route accepts a workspace ID from the client.
- **IDs**: UUID strings. `review_id` is the customer's source ID and is unique per upload; it is never sent to the model as an instruction and is never taken from model output.
- **Request ID**: every response carries `X-Request-ID` (echoed if supplied, generated otherwise).
- **Errors**: `{"error": {"code", "message", "request_id", "details": [{"row", "field", "code", "message"}]}}`. Stable codes: `unauthenticated` 401, `not_found` 404, `validation_error` 422, `invalid_csv` 422, `empty_upload` 422, `payload_too_large` 413, `conflict` 409, `live_ai_disabled` 503.
- **Pagination**: `page` (1-based), `page_size` (1–100, default 25) → `{items, total, page, page_size}`.
- **Idempotency**: `POST /analyses` and `POST /demo` accept `Idempotency-Key` (≤ 100 chars). Same key in the same workspace → same analysis. A second analysis for the same upload also returns the existing analysis.
- **Health** (unversioned): `GET /health/live`, `GET /health/ready` (database reachable).

## Operations and permissions

All operations below are workspace-member only (the session's workspace).

| Method & path | Purpose | Success | Denied / failure |
|---|---|---|---|
| `POST /sessions` | Create anonymous demo workspace + session | 201 `Session` + cookie | — |
| `GET /sessions/me` | Current workspace | 200 `Session` | 401 |
| `POST /uploads` (multipart `file`) | Parse and validate CSV | 201 `Upload` with preview and exclusions | 401; 413 > 2 MB; 422 `invalid_csv` (encoding, missing columns, no data rows) |
| `GET /uploads/{id}` | Re-read validation result | 200 `Upload` | 401; 404 foreign |
| `POST /demo` | Load labelled synthetic 200-review dataset and start analysis | 202 `Analysis` (`is_demo: true`) | 401 |
| `POST /analyses` `{upload_id}` | Start analysis job | 202 `Analysis` | 401; 404 foreign upload; 422 `empty_upload` |
| `GET /analyses` | History, newest first, paginated | 200 page of `Analysis` | 401 |
| `GET /analyses/{id}` | One analysis | 200 `Analysis` | 401; 404 |
| `GET /analyses/{id}/status` | Progress, reconciled counts | 200 `AnalysisStatus` | 401; 404 |
| `POST /analyses/{id}/retry` | Re-queue failed rows only | 202 `Analysis` | 401; 404; 409 nothing to retry or still running |
| `DELETE /analyses/{id}` | Cancel pending work, purge analysis, results, reports and its upload | 204 | 401; 404 |
| `GET /analyses/{id}/reviews` | Search + filters, paginated | 200 page of `Review` | 401; 404; 422 bad filter |
| `GET /analyses/{id}/export` | Excel-safe UTF-8 BOM CSV | 200 `text/csv` | 401; 404 |
| `GET /analyses/{id}/dashboard` | pandas metrics, optional `date_from`/`date_to` | 200 `Dashboard` | 401; 404 |
| `GET /analyses/{id}/weeks` | Weeks (Mon–Sun, Asia/Kolkata) with row counts | 200 `[Week]` | 401; 404 |
| `GET /analyses/{id}/report?week_start=YYYY-MM-DD` | Weekly report. Read-only: verified numbers recomputed on every read, AI insights from the week's job. Never calls a model | 200 `Report` | 401; 404; 422 week_start not a Monday |
| `POST /analyses/{id}/report/insights?week_start=YYYY-MM-DD` | Queue AI insights for the week's current data. Idempotent: no new job while one for the same data is pending, processing or ready; re-queues a failed job or one whose data changed | 202 `Report` | 401; 404; 422 week_start not a Monday |
| `GET /reviews/{id}` | Source, six fields, status | 200 `Review` | 401; 404 |
| `PATCH /reviews/{id}` `{status: open\|resolved}` | Resolve / reopen. Never changes urgency | 200 `Review` | 401; 404; 409 row not analysed |

### Review filters

`q` (case-insensitive substring of review text, review ID or summary), `date_from`, `date_to` (ISO dates, inclusive), and repeatable `platform`, `language`, `rating`, `category`, `urgency`, `sentiment`, `status`. `status` ∈ `open`, `resolved`, `needs_review`, `pending`. All filters combine with AND; repeated values of one filter combine with OR. Sorted by urgency (high first), then date descending, then review ID.

### CSV upload rules (A1)

Required header: `review_id,date,platform,rating,review_text` (order free, case-insensitive, extra columns ignored and reported). UTF-8 with or without BOM; quoted commas and newlines allowed. Row numbers follow spreadsheet convention (header = row 1). Per-row exclusion codes: `missing_review_id`, `review_id_too_long`, `duplicate_review_id` (later occurrences, referencing the first row), `invalid_date` (must be `YYYY-MM-DD`), `missing_platform`, `invalid_rating` (integer 1–5), `missing_review_text`, `review_text_too_long` (> 5000 chars). Max 2 MB and 2000 data rows. A file with zero valid rows is stored as `rejected` and cannot start a job.

### Export columns (A3)

`review_id,date,platform,rating,review_text,sentiment,category,urgency,language,summary,suggested_reply,status`. UTF-8 with BOM, CRLF line endings, every field quoted. Any cell starting with `=`, `+`, `-`, `@`, tab or carriage return is prefixed with `'`.

## Shapes (summary)

- `Session {workspace_id, workspace_name, created_at, ai_mode: demo|live, ai_provider}`
- `Upload {id, filename, status: validated|rejected, total_rows, valid_rows, excluded_rows, preview[≤20 rows], exclusions[{row, review_id, reasons[{code, message}]}], extra_columns[], is_demo, created_at}`
- `Analysis {id, upload_id, filename, status: queued|running|completed|partial|failed|cancelled, mode: demo|live, provider, is_demo, total, done, failed, pending, created_at, started_at, finished_at}`
- `AnalysisStatus {id, status, total, done, failed, pending, processing, progress, reconciled}` where `reconciled ⇔ done + failed + pending + processing = total`
- `Review {id, analysis_id, review_id, date, platform, rating, review_text, state: pending|processing|done|failed, sentiment, category, urgency, language, summary, suggested_reply, status: open|resolved|needs_review|pending, attempts, last_error, resolved_at}`
- `Dashboard {analysis_id, date_from, date_to, totals{uploaded, analysed, failed, pending}, mean_rating{value, denominator}, sentiment[], category[], platform[], language[], urgency[], daily[], urgent{high_open, high_resolved, high_total}, denominators{…}}` — every distribution item is `{key, count, pct}` with `pct` over the stated denominator.
- `Report {analysis_id, week_start, week_end, timezone, status: not_started|pending|processing|ready|insufficient_data|ai_unavailable, mode, provider, verified{…pandas numbers…}, complaints[{title, explanation, review_ids[], count}], praises[…], actions[{action, rationale, review_ids[]}], generated_at}`

## AI contract

See `docs/architecture/overview.md#ai-workflows`. Chain 1 output `ReviewAnalysis{sentiment, category, urgency, language, summary, suggested_reply}`; chain 2 output `WeeklyInsights{complaints, praises, actions}`. Both validated by Pydantic; review IDs are attached outside the model output and verified against the input set.

## Data

| Entity | Scope | Keys / invariants | Retention |
|---|---|---|---|
| `workspaces` | root | UUID | purged with its data |
| `sessions` | workspace | `token_hash` unique (SHA-256 of a random 32-byte token; raw token only in the cookie) | 30 days |
| `uploads` | workspace | index `(workspace_id, created_at)` | 30 days after creation, or with its analysis |
| `upload_rows` | upload | unique `(upload_id, review_id)` | with upload |
| `analyses` | workspace | unique `upload_id`; unique `(workspace_id, idempotency_key)`; index `(status)` | 30 days, or `DELETE` |
| `review_results` | analysis | unique `(analysis_id, review_id)`; index `(analysis_id, state)`, `(analysis_id, urgency)` | with analysis |
| `reports` | analysis | unique `(analysis_id, week_start)` | with analysis |

Every child row also stores `workspace_id`, and every query filters by it. Deletion cascades at the database level.

## Accepted, denied and replay examples

```http
POST /api/v1/analyses            Cookie: unar_session=A   Idempotency-Key: k1   {"upload_id": "<A's upload>"}
→ 202 {"id": "an1", "status": "queued", ...}
POST /api/v1/analyses            Cookie: unar_session=A   Idempotency-Key: k1   {"upload_id": "<A's upload>"}
→ 202 {"id": "an1", ...}                          # replay returns the same job
POST /api/v1/analyses            Cookie: unar_session=B   {"upload_id": "<A's upload>"}
→ 404 {"error": {"code": "not_found", ...}}       # foreign ID hidden
GET  /api/v1/analyses/an1/status (no cookie)
→ 401 {"error": {"code": "unauthenticated", ...}}
POST /api/v1/uploads  (file with header review_id,date,rating)
→ 422 {"error": {"code": "invalid_csv", "details": [{"row": 1, "field": "platform", "code": "missing_column"}, ...]}}
```
