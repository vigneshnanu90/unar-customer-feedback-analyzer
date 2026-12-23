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
3. Worker loop → picks an analysis in `queued|running`, re-verifies it still exists in its workspace, claims up to 20 rows (`pending`, or `processing` with expired lease), runs chain 1 with max concurrency 5, commits each valid row independently, marks rows that exhaust retries as `failed` (`needs_review`). Finalizes `completed | partial | failed`.
4. Reads → reviews, dashboard (pandas), weeks, report (pandas numbers + chain 2 prose, cached per week), export.
5. Retention → worker purges workspaces' uploads / analyses older than 30 days, and sessions past expiry, once per hour.

## AI workflows

**Chain 1 — review classification** (`app/ai/classify.py`): `ChatPromptTemplate` → structured model (`with_structured_output(ReviewAnalysis)` for OpenAI and Gemini; deterministic fixture runnable in demo mode) → post-validation (`ReviewAnalysis` Pydantic model with enums; summary must be one English sentence; reply must not promise refunds or claim completed action). Review text is wrapped in `<review>` delimiters and the system prompt states it is untrusted data. No tools. `review_id` is never part of the model output. Batch 20, `max_concurrency` 5, 30 s timeout per attempt, two retries with exponential backoff (429, timeout, malformed output, validation failure), then `needs_review`. Multilingual HIGH-urgency keyword signals can raise a model's urgency to high but never lower it.

**Chain 2 — weekly insights** (`app/ai/insights.py`): pandas selects the week's analysed rows and builds compact items `{id, sentiment, category, urgency, summary}`; items are chunked (≤ 80 per call). Output `WeeklyInsights` themes reference IDs only. Post-validation drops unknown IDs, deduplicates, rejects prose containing invented numbers (numbers belong to pandas; real review IDs and dish names such as "chicken 65" copied from the input are allowed), and requires exactly three actions when at least three analysed rows exist. Counts per theme are computed from the validated IDs, never by the model. Empty week → `insufficient_data`.

**Providers** (`app/ai/providers.py`): `fixture` (default, deterministic keyword rules over English, Tamil and Tanglish, labelled demo) `openai` (`langchain-openai` `ChatOpenAI`, model `gpt-4o-mini`, function-calling structured output, SDK retries off) and the optional `gemini` (`langchain-google-genai`). A live provider is constructed only when `UNAR_LIVE_AI_ENABLED=true`, its key and model (and, for Gemini, region) and the model's list prices are set; otherwise the API returns `503 live_ai_disabled` naming what is missing. A cost guard prices each invocation worst-case, retries included, and refuses it above `UNAR_AI_MAX_COST_USD` (USD 0.05) before sending. Multilingual keyword rules can raise urgency to high but never lower it.

## Security and privacy notes

Raw review text and tokens are never logged (request log records method, path template, status, duration, request ID). Secrets only in `backend/.env` (ignored). CORS restricted to the configured frontend origin. Upload size and row limits. CSV formula neutralization on export. Model input is delimited and treated as data; model output is schema-validated and never executed.

## Permission matrix

| Resource | Owner workspace member | Other workspace | No session |
|---|---|---|---|
| uploads, analyses, reviews, dashboard, reports, export | read / write | 404 | 401 |
| worker processing | claims only rows whose analysis still exists; re-checks before every batch and write | — | — |
