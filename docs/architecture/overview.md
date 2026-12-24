# Unar architecture

Modular monolith: one FastAPI API, one resumable Python worker, one PostgreSQL database, one React SPA. Contract: [`contracts/api.md`](../../contracts/api.md).

## Runtime versions

Python 3.11+ (developed and tested on 3.12), Node 20+ (developed on 24), PostgreSQL 16 (Docker image `postgres:16-alpine`). Exact dependency versions are locked in `backend/requirements.lock` and `frontend/package-lock.json`.

## Layout

```
backend/
  app/config.py        settings from environment / backend/.env (ignored)
  app/db.py            SQLAlchemy 2 sync engine + session factory
  app/models/          SQLAlchemy ORM entities
  app/schemas/         Pydantic public response/request models
  app/auth/            session cookie, workspace resolution
  app/routers/         /api/v1 routes (thin)
  app/services/        csv validation, analyses, worker, reviews, dashboard, reports, export, retention
  app/ai/              chain 1 + chain 2 (LCEL), providers: fixture | openai | gemini
  app/main.py          app factory, error handlers, request IDs
  app/worker.py        `python -m app.worker` polling loop
  alembic/             Alembic migrations
  tests/               pytest, SQLite by default, PostgreSQL when UNAR_TEST_DATABASE_URL is set
frontend/src/
  api/                 generated schema.ts + typed fetch client
  components/          shell, ui primitives (shadcn/ui pattern), brand mark
  features/            dashboard, upload, reviews, urgent, reports, history
  creative/            motion presets with reduced-motion fallback
  i18n/                en + ta strings
```

## Decisions

| # | Decision | Alternatives | Reason |
|---|---|---|---|
| D1 | Sync SQLAlchemy + sync FastAPI handlers | async stack | Rule: pair sync clients with sync handlers; volume is 200–500 rows |
| D2 | Worker = DB-backed job table, rows claimed with `FOR UPDATE SKIP LOCKED` and a lease | Celery/Redis | No new infrastructure; per-row checkpoints survive crashes; lease expiry resumes rows stuck in `processing` |
| D3 | Optional in-process worker thread (`UNAR_INLINE_WORKER=true`) for single-command local runs | always separate process | Windows convenience; Docker Compose runs the worker as its own service |
| D4 | Anonymous session cookie per workspace | JWT, sign-in | Brief: no sign-up; token stored only as SHA-256 hash |
| D5 | Results denormalize source fields (`date, platform, rating, review_text`) | join to `upload_rows` | Simple filtered queries and export; upload rows keep the validated input |
| D6 | All metrics in pandas from stored rows | SQL aggregates, model numbers | The model never produces displayed numbers; one tested code path |
| D7 | AI provider interface with a deterministic fixture provider, an OpenAI adapter (gpt-4o-mini by default) and an optional Gemini adapter | mock at HTTP level | Same LCEL chain for both; fixture output always labelled `mode: demo` |
| D8 | Typed client generated with `openapi-typescript` from `contracts/openapi.json` | hand-written types | Contract-first; compilation proves client/schema agreement |
| D9 | shadcn/ui pattern components copied into `frontend/src/components/ui` (Radix + cva) | shadcn CLI | Avoid remote registry fetch; identical result |

## Data flow

1. `POST /uploads` → `services/csv_validation.py` parses with `csv` (utf-8-sig), validates per row, stores `uploads` + valid `upload_rows`, returns preview and exclusions.
2. `POST /analyses` → creates `analyses` (queued) and one `review_results` row per valid upload row (`state=pending`) in one transaction. Idempotency by key and by upload.
3. Worker loop → first runs one queued weekly-report job, if any, then picks an analysis in `queued|running` and re-verifies it still exists in its workspace. It claims up to 20 rows (`pending`, or `processing` with an expired lease) under a fresh claim token. It runs chain 1 with max concurrency 5 and commits each row as soon as its result arrives. Rows that exhaust retries are marked `failed` (`needs_review`). Finalizes `completed | partial | failed`.
4. Reads → reviews, dashboard (pandas), weeks, report (pandas numbers on every read + chain 2 prose from the week's job), export.

### Worker ownership

- **Claim token.** Each claim writes a new UUID to `review_results.claim_token`. Every later write or lease renewal is a conditional `UPDATE … WHERE claim_token = mine AND state = 'processing'` and also checks that the analysis is still active. A worker whose lease expired and whose rows were reclaimed, retried or deleted therefore cannot overwrite them; its late result is dropped.
- **Lease renewal.** A heartbeat thread renews the batch's leases every `UNAR_LEASE_SECONDS / 3`, so a slow model call does not let another worker reclaim a row that is still being processed. Rows whose renewal fails are treated as lost and are not written.
- **Shutdown.** On a stop signal, rows not yet started are released back to `pending`. Finalization locks the analysis row (`SELECT … FOR UPDATE`, active statuses only), and so does `retry_failed`, so a stale finalizer cannot overwrite a retry.
- **Guarantees.** Results are stored at most once per row. Model calls are *at least once*: after a crash or an expired lease, a row whose call had already been sent may be sent again, and the provider may bill both. A timed-out attempt is abandoned, not cancelled.

### Weekly report lifecycle

- The `reports` row for an analysis and week is the job. Its statuses are `pending → processing → ready | failed`; the API reports `not_started` when no job exists and `ai_unavailable` for `failed`.
- **Reading.** `GET …/report` never calls a model. It recomputes the verified numbers and returns the job's state.
- **Requesting.** `POST …/report/insights` (202) queues a job. It is keyed by a fingerprint of the week's analysed rows, the provider and `PROMPT_VERSION`. Repeating the request while that job is pending, processing or ready does nothing. A failed job, or one whose data has changed (for example after a review retry), is re-queued with a new claim token, so a worker still running the obsolete job cannot publish.
- **Worker.** It claims with a lease and renews it while generating. It publishes only if it still holds the token. After `MAX_CLAIMS = 3` claims the job is marked `failed` (`abandoned`) instead of looping.
- **Cost.** Before any model call, the whole report's worst case (all chunks, all retries) is checked against `UNAR_AI_MAX_REPORT_COST_USD`. Over the ceiling, nothing is sent and the job fails with `cost_ceiling`.
- **Frontend.** The page polls every 2 s at first, backing off to 10 s, and stops in a terminal state. A response for an earlier week never replaces the current one.
- Reports cached before this change keep `prompt_version = 1` and their original fingerprint, so they are served as-is after the upgrade.
5. Retention → worker purges workspaces' uploads / analyses older than 30 days, and sessions past expiry, once per hour.

## AI workflows

**Chain 1 — review classification** (`app/ai/classify.py`): `ChatPromptTemplate` → structured model (`with_structured_output(ReviewAnalysis)` for OpenAI and Gemini; deterministic fixture runnable in demo mode) → post-validation (`ReviewAnalysis` Pydantic model with enums; summary must be one English sentence and may not report a foreign object the review denies; the language label must match the review's script; reply must not promise refunds or claim completed action, and may acknowledge a refund or resolution only when the review confirms it, `app/ai/claims.py`). Review text is wrapped in `<review>` delimiters and the system prompt states it is untrusted data. No tools. `review_id` is never part of the model output. Batch 20, `max_concurrency` 5, 30 s timeout per attempt, two retries with exponential backoff (429, timeout, malformed output, validation failure), then `needs_review`. Multilingual HIGH-urgency policy signals (`app/ai/signals.py`) can raise a model's urgency to high but never lower it.

**Chain 2 — weekly insights** (`app/ai/insights.py`): pandas selects the week's analysed rows and builds compact items `{id, sentiment, category, urgency, summary}`; items are chunked (≤ 80 per call). Output `WeeklyInsights` themes reference IDs only. Post-validation drops unknown IDs, deduplicates, rejects prose containing invented numbers (numbers belong to pandas; real review IDs and dish names such as "chicken 65" copied from the input are allowed), and requires exactly three actions when at least three analysed rows exist. Counts per theme are computed from the validated IDs, never by the model. Empty week → `insufficient_data`.

**Providers** (`app/ai/providers.py`): `fixture` (default, the built-in demo analyser: deterministic policy rules over English, Tamil and Tanglish, labelled demo) `openai` (`langchain-openai` `ChatOpenAI`, model `gpt-4o-mini`, function-calling structured output, SDK retries off) and the optional `gemini` (`langchain-google-genai`). A live provider is constructed only when `UNAR_LIVE_AI_ENABLED=true`, its key and model (and, for Gemini, region) and the model's list prices are set; otherwise the API returns `503 live_ai_disabled` naming what is missing. A cost guard prices each invocation worst-case, retries included, and refuses it above `UNAR_AI_MAX_COST_USD` (USD 0.05) before sending. Multilingual keyword rules can raise urgency to high but never lower it.

## Security and privacy notes

Raw review text and tokens are never logged (request log records method, path template, status, duration, request ID). Secrets only in `backend/.env` (ignored). CORS restricted to the configured frontend origin. Upload size and row limits. CSV formula neutralization on export. Model input is delimited and treated as data; model output is schema-validated and never executed.

## Permission matrix

| Resource | Owner workspace member | Other workspace | No session |
|---|---|---|---|
| uploads, analyses, reviews, dashboard, reports, export | read / write | 404 | 401 |
| worker processing | claims only rows whose analysis still exists; re-checks before every batch and write | — | — |
