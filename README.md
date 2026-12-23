# Unar (உணர்)

**AI-Powered Customer Feedback Analyzer**

ஆயிரம் கருத்துகள். ஆழமான புரிதல்.
*A thousand opinions. A deeper understanding.*

Unar helps restaurant teams in India make sense of hundreds of customer reviews from Google, Zomato, Swiggy and Amazon, written in English, Tamil or Tanglish. Upload a CSV and Unar classifies every review, flags the complaints that need a reply today, drafts a polite response for a human to check, and writes a weekly report whose numbers are calculated from your data, not by the AI model.

![Unar dashboard](docs/images/dashboard.png)

---

## Contents

- [Product overview](#product-overview)
- [Problem statement](#problem-statement)
- [Key features](#key-features)
- [Screenshots](#screenshots)
- [Supported languages](#supported-languages)
- [Technology stack](#technology-stack)
- [System architecture](#system-architecture)
- [AI analysis workflow](#ai-analysis-workflow)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Environment variables](#environment-variables)
- [Running with Docker Compose](#running-with-docker-compose)
- [Demo mode](#demo-mode)
- [Live AI provider configuration](#live-ai-provider-configuration)
- [Sample CSV input](#sample-csv-input)
- [Expected analysis output](#expected-analysis-output)
- [API documentation](#api-documentation)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Future improvements](#future-improvements)

---

## Product overview

Unar is a web application with a FastAPI backend, a PostgreSQL database, a background worker and a React frontend.

1. **Upload** a CSV export of reviews. Unar validates every row and explains each exclusion with its row number.
2. **Analyse.** A worker classifies each review: sentiment, topic, urgency and language, plus a one-sentence English summary and a suggested reply.
3. **Triage** urgent complaints in an inbox, filter and search all reviews, and mark items resolved.
4. **Understand** the batch on a dashboard and in a weekly report (Monday–Sunday, India time) with top complaints, praises and three suggested actions.
5. **Export** the results as an Excel-safe CSV.

Every analysis runs in one of two modes, and the interface always shows which:

- **Demo:** a free, deterministic rule-based classifier that runs offline.
- **Live AI:** OpenAI `gpt-4o-mini` by default, with Google Gemini as an option. It is off until you enable it.

## Problem statement

Restaurant managers receive a steady stream of reviews across several platforms. Reading them dashboard by dashboard, copying them into spreadsheets and replying ad hoc takes hours. Reviews in Tamil and Tanglish are often skipped entirely, and the most serious complaints (food safety, abusive staff, wrong orders) can go unanswered for days.

Unar's goal: a support lead can see what needs a reply today, and a manager can read a verified summary of last week, in about five minutes.

## Key features

| Area | What it does |
|---|---|
| CSV upload and validation | Columns `review_id, date, platform, rating, review_text` in any order; UTF-8 with or without BOM; up to 2 MB and 2,000 rows. Per-row exclusions with reasons (invalid date, rating outside 1–5, blank text, duplicate ID…) and a preview before anything is analysed. |
| AI classification | Six validated fields per review: sentiment, category (`food_quality`, `delivery`, `price`, `staff`, `packaging`, `app`), urgency (`high`/`medium`/`low`), language, English summary and suggested reply. |
| Urgency safety net | Multilingual keyword signals (for example food poisoning, hair in food, abusive staff, wrong order) can raise urgency to *high* but never lower it. |
| Reply guardrails | Suggested replies may not promise refunds or compensation, or claim an action was already taken. Replies are copy-only; Unar never posts anything. |
| Urgent inbox | Open high-urgency complaints first, with a detail drawer, copyable reply and resolve/reopen. |
| Review explorer | Full-text search plus combinable filters by date, platform, language, rating, category, urgency, sentiment and status. |
| Dashboard | Totals, mean rating, negative share, urgent counts and charts by sentiment, topic, platform, language and day, all computed with pandas from stored rows. Chart segments drill into the matching reviews. |
| Weekly report | Up to three complaint themes, top praises and exactly three actions, each linked to real supporting reviews. Prose containing invented numbers or unknown review IDs is rejected. |
| History | Past batches, with retry for failed rows and deletion of a batch and its data. |
| Export | UTF-8 BOM CSV with every field quoted and spreadsheet formulas neutralised (`=`, `+`, `-`, `@`). |
| Bilingual interface | English and Tamil UI with a header toggle that persists. |
| Resilient processing | Jobs survive worker crashes: rows are checkpointed and leased, and transient model failures are retried with backoff. |
| Cost control | Each live model call is priced worst-case before sending and refused above a configurable ceiling (default USD 0.05, retries included). |
| Privacy defaults | Anonymous workspace sessions (httpOnly cookie), strict workspace isolation, no review text or secrets in logs, 30-day retention purge. |

## Screenshots

| Upload and validation | Urgent inbox with review drawer |
|---|---|
| ![Upload validation with row-level exclusions](docs/images/upload-validation.png) | ![Urgent inbox with suggested reply](docs/images/urgent-inbox-drawer.png) |

| Weekly report | Tamil interface |
|---|---|
| ![Weekly report with verified numbers and actions](docs/images/weekly-report.png) | ![Dashboard in Tamil](docs/images/dashboard-tamil.png) |

![Analysis history](docs/images/history.png)

All screenshots use synthetic data.

## Supported languages

| Language | Review analysis | Interface |
|---|---|---|
| English | ✅ | ✅ |
| Tamil (தமிழ்) | ✅ | ✅ (machine-drafted strings, pending native-speaker review) |
| Tanglish (Tamil in Latin script, often mixed with English) | ✅ | — |

Summaries and suggested replies are written in English.

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI primitives, TanStack Query, React Router, Recharts, Motion |
| Backend | Python 3.11+ (tested on 3.12), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, pandas |
| AI | LangChain (LCEL), `langchain-openai` (OpenAI `gpt-4o-mini`), optional `langchain-google-genai` (Gemini), deterministic fixture provider |
| Database | PostgreSQL 16 (SQLite is used only by the backend unit tests) |
| Infrastructure | Docker Compose, nginx (serves the built SPA and proxies `/api`), GitHub Actions CI |
| Testing | pytest, Vitest, Testing Library, Playwright with axe-core accessibility checks, ruff, mypy, ESLint |

Exact versions are locked in [`backend/requirements.lock`](backend/requirements.lock) and [`frontend/package-lock.json`](frontend/package-lock.json).

## System architecture

Unar is a modular monolith: one API, one resumable worker, one database and one single-page app. The worker can run as its own process (Docker Compose) or as a thread inside the API for single-command local development (`UNAR_INLINE_WORKER=true`).

```mermaid
flowchart LR
    U[Browser<br/>React SPA] -->|/api/v1 + session cookie| W[nginx<br/>static SPA + reverse proxy]
    W --> A[FastAPI API<br/>validation, triage, dashboard, reports, export]
    A <--> D[(PostgreSQL 16)]
    K[Worker<br/>python -m app.worker] <--> D
    K -->|chain 1: classify reviews| P{AI provider}
    A -->|chain 2: weekly insights| P
    P --> F[Fixture provider<br/>demo, offline, free]
    P --> O[OpenAI gpt-4o-mini<br/>live, opt-in]
    P --> G[Google Gemini<br/>live, optional]
```

In development, the Vite dev server takes nginx's place and proxies `/api` to the API on port 8000.

Details: [architecture overview](docs/architecture/overview.md) · [product brief](docs/product/brief.md) · [design system](design/design-system.md).

## AI analysis workflow

```mermaid
sequenceDiagram
    participant UI as Web app
    participant API as FastAPI
    participant DB as PostgreSQL
    participant WK as Worker
    participant AI as AI provider
    UI->>API: POST /uploads (CSV)
    API->>DB: store validated rows + exclusions
    UI->>API: POST /analyses {upload_id}
    API->>DB: create job + one pending result per row
    API-->>UI: 202 Accepted
    loop batches of 20 rows (max 5 concurrent calls)
        WK->>DB: claim rows (FOR UPDATE SKIP LOCKED + lease)
        WK->>AI: chain 1: classify (review text delimited as untrusted data)
        AI-->>WK: structured ReviewAnalysis
        WK->>WK: validate schema, guardrails, urgency safety net
        WK->>DB: commit each row (or needs_review after retries)
    end
    UI->>API: GET /analyses/{id}/report?week_start=…
    API->>API: pandas computes every number
    API->>AI: chain 2: themes + actions referencing review IDs only
    API->>API: reject unknown IDs and invented numbers
    API-->>UI: verified numbers + grounded prose
```

- **Chain 1, review classification** ([`backend/app/ai/classify.py`](backend/app/ai/classify.py)): a prompt template feeds a structured-output model, and the result is checked by a Pydantic schema plus guardrails (one English sentence for the summary; no refund promises or claimed actions in replies). Each attempt times out after 30 s. Rate limits, timeouts and malformed output get up to 2 retries with exponential backoff; after that the row is marked `needs_review` and can be retried from History.
- **Chain 2, weekly insights** ([`backend/app/ai/insights.py`](backend/app/ai/insights.py)): pandas selects the week's analysed rows and builds compact items (ID, sentiment, category, urgency, summary), chunked at most 80 per call. The model returns themes and actions that reference review IDs; the counts shown beside them are computed by the app from those IDs.
- **Prompt-injection defence:** review text is wrapped in delimiters and declared untrusted, the model has no tools, and review IDs are never taken from model output.

## Project structure

```
unar-customer-feedback-analyzer/
├── backend/                 FastAPI application
│   ├── app/
│   │   ├── ai/              LangChain chains, prompts, providers, guardrails, fixture classifier
│   │   ├── auth/            anonymous session cookie and workspace resolution
│   │   ├── models/          SQLAlchemy ORM models
│   │   ├── routers/         /api/v1 routes
│   │   ├── schemas/         Pydantic request/response models
│   │   ├── services/        CSV validation, analyses, processing, dashboard, reports, export, retention
│   │   ├── config.py        settings from environment / backend/.env
│   │   ├── main.py          application factory
│   │   └── worker.py        background worker entry point
│   ├── alembic/             database migrations
│   ├── scripts/             export_openapi.py
│   ├── tests/               pytest suite
│   ├── .env.example         configuration template
│   ├── requirements.txt     direct dependencies
│   ├── requirements.lock    pinned runtime dependencies
│   └── requirements-dev.txt lint/type/coverage tooling
├── frontend/                React + Vite single-page app
│   ├── src/
│   │   ├── api/             typed client generated from contracts/openapi.json
│   │   ├── components/      app shell and UI primitives
│   │   ├── features/        dashboard, upload, reviews, urgent, reports, history, entry
│   │   ├── i18n/            English and Tamil strings
│   │   └── creative/        motion presets with reduced-motion fallback
│   └── playwright.config.ts end-to-end test configuration
├── contracts/               API contract (api.md) and generated OpenAPI schema
├── design/                  design system, tokens and brand mark
├── docs/                    architecture, product brief, setup, API, deployment, images
├── infra/                   Dockerfiles, docker-compose.yml, nginx.conf, dev.ps1, RUNBOOK.md
├── samples/                 synthetic review CSVs and their generator
├── tests/product/           Playwright journeys and the AI evaluation script
└── .github/workflows/       CI (product.yml)
```

## Getting started

### Prerequisites

- **Python 3.11+** (3.12 recommended)
- **Node.js 20+** (CI uses Node 24) and npm
- **PostgreSQL 16**: easiest through **Docker Desktop**, or any local PostgreSQL 16 server
- Git

### 1. Clone

```bash
git clone https://github.com/vigneshnanu90/unar-customer-feedback-analyzer.git
cd unar-customer-feedback-analyzer
```

### Option A: one command on Windows

[`infra/dev.ps1`](infra/dev.ps1) starts PostgreSQL in Docker, installs dependencies, creates `backend/.env` from the example if it is missing, applies migrations, and opens the API (with the inline worker) and the Vite dev server in two windows.

```powershell
powershell -ExecutionPolicy Bypass -File infra\dev.ps1
# Port 5432 already taken by another PostgreSQL?
powershell -ExecutionPolicy Bypass -File infra\dev.ps1 -DbPort 55433
# Later runs, without reinstalling dependencies:
powershell -ExecutionPolicy Bypass -File infra\dev.ps1 -SkipInstall
```

Open **http://localhost:5173**. API docs are at **http://localhost:8000/docs**.

### Option B: step by step (any OS)

**Database setup.** Start PostgreSQL 16 from the Compose file:

```bash
docker compose -f infra/docker-compose.yml up -d db
```

This creates database `unar`, user `unar` and password `unar-local-only` on `127.0.0.1:5432`. Set `UNAR_DB_PORT=55433` beforehand to use a different host port. To use your own server instead, create a database and point `DATABASE_URL` at it.

**Backend:**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env              # Windows: copy .env.example .env
python -m alembic upgrade head    # create the schema
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Background worker.** With `UNAR_INLINE_WORKER=true` (the default in `.env.example`), the worker runs inside the API process and nothing else is needed. To run it as a separate process, set `UNAR_INLINE_WORKER=false` and start:

```bash
cd backend
python -m app.worker
```

**Frontend** (in a new terminal):

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173, proxies /api to http://127.0.0.1:8000
```

Set `UNAR_API_URL` to point the dev proxy at a different API address. More detail, including ports and platform notes, is in [docs/setup.md](docs/setup.md).

## Environment variables

Backend settings are read from the process environment and from `backend/.env` (git-ignored). Copy [`backend/.env.example`](backend/.env.example) to start.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://unar:unar@localhost:5432/unar` | SQLAlchemy URL (`.env.example` uses the Compose password `unar-local-only`) |
| `UNAR_FRONTEND_ORIGIN` | `http://localhost:5173` | Allowed CORS origin |
| `UNAR_COOKIE_SECURE` | `false` | Set `true` when served over HTTPS |
| `UNAR_INLINE_WORKER` | `false` (`true` in `.env.example`) | Run the worker inside the API process |
| `UNAR_WORKER_POLL_SECONDS` | `1` | Worker polling interval |
| `UNAR_RETENTION_DAYS` / `UNAR_SESSION_DAYS` | `30` / `30` | Data purge and session lifetime |
| `UNAR_MAX_UPLOAD_BYTES` / `UNAR_MAX_UPLOAD_ROWS` | `2097152` / `2000` | Upload limits |
| `UNAR_SAMPLES_DIR` / `UNAR_DEMO_DATASET` | `samples/` / `unar-synthetic-200.csv` | Dataset used by **Try demo** |
| `UNAR_AI_PROVIDER` | `fixture` | `fixture`, `openai` or `gemini` |
| `UNAR_LIVE_AI_ENABLED` | `false` | Must be `true` for any live provider |
| `OPENAI_API_KEY` | — | OpenAI key (secret) |
| `UNAR_OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model |
| `UNAR_OPENAI_BASE_URL` | — | Optional alternative endpoint (for example a data-residency URL) |
| `GOOGLE_API_KEY`, `UNAR_GEMINI_MODEL`, `UNAR_GEMINI_REGION` | — | Optional Gemini provider |
| `UNAR_AI_INPUT_USD_PER_MTOK` / `UNAR_AI_OUTPUT_USD_PER_MTOK` | `0` | Model list prices in USD per million tokens (required for live mode) |
| `UNAR_AI_MAX_COST_USD` | `0.05` | Ceiling per model invocation, retries included |
| `UNAR_AI_MAX_OUTPUT_TOKENS` | `800` | Output token allowance |
| `UNAR_AI_TEMPERATURE` | `0` | Blank omits the parameter |
| `UNAR_AI_BATCH_SIZE` / `UNAR_AI_MAX_CONCURRENCY` | `20` / `5` | Worker batch size and parallel calls |
| `UNAR_AI_TIMEOUT_SECONDS` / `UNAR_AI_MAX_RETRIES` / `UNAR_AI_BACKOFF_SECONDS` | `30` / `2` / `1` | Per-attempt timeout and retry policy |
| `UNAR_LEASE_SECONDS` | `120` | How long a worker holds a claimed row |

Never commit real keys. `.env` files are git-ignored and excluded from Docker build contexts.

## Running with Docker Compose

Run the full stack (database, migrations, API, worker and nginx-served frontend):

```bash
docker compose -f infra/docker-compose.yml up --build -d
```

| Service | Role | Host address |
|---|---|---|
| `db` | PostgreSQL 16, volume `unar-db` | `127.0.0.1:5432` (`UNAR_DB_PORT`) |
| `migrate` | one-off `alembic upgrade head` | — |
| `api` | FastAPI on uvicorn, health-checked | http://localhost:8000 (`UNAR_API_PORT`) |
| `worker` | `python -m app.worker` | — |
| `web` | nginx serving the SPA and proxying `/api` | **http://localhost:8080** (`UNAR_WEB_PORT`) |

Ports bind to `127.0.0.1` only. Compose reads the AI variables from your shell or from `infra/.env` (git-ignored); see [docs/deployment.md](docs/deployment.md). Stop with `docker compose -f infra/docker-compose.yml down` (add `-v` to delete the database volume). Health checks, backups, logs and incident handling are covered in the [operations runbook](infra/RUNBOOK.md).

## Demo mode

Click **Try demo** on the start page. Unar loads [`samples/unar-synthetic-200.csv`](samples/unar-synthetic-200.csv) (200 synthetic reviews) and analyses it with the **fixture provider**: deterministic keyword rules for English, Tamil and Tanglish. Demo mode:

- works offline, needs no API key and costs nothing;
- is always used for **Try demo**, even when live AI is enabled;
- is clearly labelled "Demo · fixture results, not live AI" throughout the interface.

With the default configuration (`UNAR_AI_PROVIDER=fixture`), uploaded CSVs are analysed in demo mode too.

## Live AI provider configuration

Live analysis is **off by default**. It sends review text to the provider and incurs usage charges, so enable it only after accepting the provider's data terms and pricing.

In `backend/.env` (or in `infra/.env` / your shell for Docker Compose):

```dotenv
UNAR_AI_PROVIDER=openai
UNAR_LIVE_AI_ENABLED=true
OPENAI_API_KEY=<your key>
UNAR_OPENAI_MODEL=gpt-4o-mini
# Check current prices on OpenAI's pricing page; they drive the cost ceiling.
UNAR_AI_INPUT_USD_PER_MTOK=0.15
UNAR_AI_OUTPUT_USD_PER_MTOK=0.60
UNAR_AI_MAX_COST_USD=0.05
```

Restart the API and worker. `GET /api/v1/sessions/me` then reports `ai_mode: live` and `ai_provider: openai:gpt-4o-mini`, and the interface shows a **Live AI** badge.

- If any required setting is missing, starting an analysis returns `503 live_ai_disabled` and lists what is missing; nothing is sent.
- Every invocation is priced worst-case before sending (every character counted as a token, plus the full output allowance, times every allowed retry). Calls above `UNAR_AI_MAX_COST_USD` are refused; the review is marked `needs_review` with error `cost_ceiling` and is not retried.
- SDK retries are disabled; Unar retries at most `UNAR_AI_MAX_RETRIES` times.
- **Gemini:** set `UNAR_AI_PROVIDER=gemini`, `GOOGLE_API_KEY`, `UNAR_GEMINI_MODEL`, `UNAR_GEMINI_REGION` and that model's prices.
- **Roll back:** set `UNAR_LIVE_AI_ENABLED=false` (or `UNAR_AI_PROVIDER=fixture`) and restart.

Set a monthly budget limit in your provider's console as a second safety net.

## Sample CSV input

Required header (column order free, case-insensitive; extra columns are ignored and reported):

```csv
review_id,date,platform,rating,review_text
UNR-20-0002,2026-12-14,Google,5,"Saapadu semma taste, romba nalla irundhuchu!"
UNR-20-0005,2026-12-14,Zomato,3,"Food was okay, nothing special. The biryani was average."
UNR-20-0010,2026-12-17,Swiggy,1,தவறான ஆர்டர் வந்தது.
```

- `date` uses `YYYY-MM-DD`; `rating` is an integer from 1 to 5; `review_text` can be up to 5,000 characters.
- Quoted commas and newlines are allowed; UTF-8 with or without BOM.

Bundled synthetic files in [`samples/`](samples/):

| File | Contents |
|---|---|
| `unar-synthetic-20.csv` | 20 mixed-language reviews: a quick first test |
| `unar-manual-30.csv` | 30 hand-written reviews for manual testing |
| `unar-synthetic-200.csv` | 200 reviews (the demo dataset) |
| `unar-synthetic-500.csv` | 500 reviews for volume testing |
| `invalid-*.csv` | Files that exercise validation: empty, missing columns, not UTF-8, all rows invalid, mixed valid/invalid |

Regenerate the synthetic sets deterministically with `python samples/generate_samples.py`. All bundled reviews are invented.

## Expected analysis output

Each analysed review gets six fields. Example from the demo (fixture) provider for `Staff romba rude ah pesunanga, thittinaanga.` (1★):

```json
{
  "sentiment": "negative",
  "category": "staff",
  "urgency": "high",
  "language": "Tanglish",
  "summary": "Customer reported abusive or disrespectful behaviour.",
  "suggested_reply": "We are very sorry to hear this and we take it seriously. Please share your order details and contact number with our support team today so a manager can look into it and get back to you personally."
}
```

| Field | Values |
|---|---|
| `sentiment` | `positive`, `neutral`, `negative` |
| `category` | `food_quality`, `delivery`, `price`, `staff`, `packaging`, `app` |
| `urgency` | `high`, `medium`, `low` |
| `language` | `English`, `Tamil`, `Tanglish` |
| `summary` | One English sentence |
| `suggested_reply` | Polite draft for a human to review; never promises refunds |

The **CSV export** contains `review_id, date, platform, rating, review_text, sentiment, category, urgency, language, summary, suggested_reply, status`.

The **weekly report** combines verified numbers (review count, mean rating, sentiment shares, high-urgency open count, negative reviews by topic) with AI-written complaint themes, praises and three actions, each listing its supporting review IDs. If the model output fails validation, the report shows the verified numbers with the notice "Insights could not be generated and verified. The numbers are still exact." instead of unverified prose.

## API documentation

With the API running:

- Interactive docs (Swagger UI): http://localhost:8000/docs
- OpenAPI JSON: http://localhost:8000/openapi.json
- Committed schema: [`contracts/openapi.json`](contracts/openapi.json), regenerated with `python backend/scripts/export_openapi.py`; the frontend's typed client is generated from it with `npm run gen:api`
- Contract, conventions and error codes: [`contracts/api.md`](contracts/api.md)
- Walkthrough with `curl` examples: [docs/api.md](docs/api.md)

All routes live under `/api/v1` and require the `unar_session` cookie created by `POST /api/v1/sessions`. Health probes: `GET /health/live` and `GET /health/ready`.

## Testing

**Backend** (SQLite by default; set `UNAR_TEST_DATABASE_URL` to a PostgreSQL URL to run against PostgreSQL, as CI does):

```bash
cd backend
pip install -r requirements.lock -r requirements-dev.txt
python -m pytest tests -q --cov=app --cov-fail-under=80
python -m ruff check app tests scripts alembic
python -m mypy app --ignore-missing-imports
```

The tests never call a paid AI provider: they force the fixture provider and ignore `backend/.env`.

**Frontend:**

```bash
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

**End-to-end** (Playwright, 9 journeys × desktop and mobile, including axe WCAG 2.2 AA checks). Requires the backend virtual environment in `backend/.venv`, a PostgreSQL database and Microsoft Edge (the config uses the `msedge` channel):

```bash
cd frontend
# default database: postgresql+psycopg://unar:unar@localhost:55432/unar_e2e
UNAR_E2E_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/unar_e2e npx playwright test
```

Playwright starts its own API (port 8010) and Vite server (port 5174) with live AI off.

**AI evaluation**, a labelled multilingual golden set (English, Tamil, Tanglish, prompt-injection and guardrail cases):

```bash
backend/.venv/bin/python tests/product/ai_eval.py          # Windows: backend\.venv\Scripts\python
```

This scores the free fixture classifier and writes `reports/quality/ai-evaluation.md`. The `--live` flag evaluates the configured live provider: it makes **paid** calls and asks for confirmation after printing the worst-case cost.

**CI:** [`.github/workflows/product.yml`](.github/workflows/product.yml) runs the backend checks against a PostgreSQL service (lint, types, migrations up and down, tests with coverage), the frontend checks and Compose validation on every push to `main` and on pull requests. It never deploys.

## Troubleshooting

| Problem | Fix |
|---|---|
| Port 5432 is already in use | Run `infra\dev.ps1 -DbPort 55433`, or set `UNAR_DB_PORT=55433` before `docker compose up` and update `DATABASE_URL`. |
| `/health/ready` returns 503 | The database is unreachable. Start it (`docker compose -f infra/docker-compose.yml up -d db`) and check `DATABASE_URL`. |
| Starting an analysis returns `503 live_ai_disabled` | Live AI is selected but not fully configured. The response lists the missing settings; either complete them or set `UNAR_AI_PROVIDER=fixture`. |
| A job stays in `running` | No worker is running. Set `UNAR_INLINE_WORKER=true` for the API or start `python -m app.worker`. Rows held by a crashed worker resume after the 120 s lease. |
| Many reviews marked `needs_review` | Provider rate limits or timeouts. Wait, then use **Retry failed rows** (progress banner or History); consider lowering `UNAR_AI_MAX_CONCURRENCY`. `cost_ceiling` means an invocation exceeded `UNAR_AI_MAX_COST_USD`. |
| Upload rejected with `invalid_csv` | Check the header names, UTF-8 encoding, and that the file has data rows. The error lists each problem. |
| Frontend shows network errors in dev | Make sure the API listens on 8000, or set `UNAR_API_URL` before `npm run dev`. |
| Cookies not kept over plain HTTP | Keep `UNAR_COOKIE_SECURE=false` locally; set it to `true` only behind HTTPS. |
| PowerShell blocks `dev.ps1` | Run it with `powershell -ExecutionPolicy Bypass -File infra\dev.ps1`. |

## Known limitations

- **No user accounts.** Each browser gets an anonymous workspace via a session cookie. There is no sign-in, sharing or role management.
- **CSV import only.** No direct integration with Google, Zomato, Swiggy or Amazon; replies are drafted but never posted.
- **English output.** Summaries and replies are in English, even for Tamil reviews.
- **Tamil interface strings** are machine-drafted and await native-speaker review.
- **The fixture classifier** is rule-based and intended for demos; it is not a substitute for a live model.
- **Live model quality** has been evaluated only on a small synthetic golden set, not on real customer data, and outputs have not had bilingual human review.
- **Retention** is fixed at 30 days by default and purges data permanently.
- **Single-week reports;** no cross-week trends. No PDF export.
- **End-to-end tests** assume Microsoft Edge is installed locally.
- **No hosted deployment** is provided; the Compose stack is intended for local or self-managed use.

## Future improvements

- Sign-in and multi-user workspaces with roles
- Direct import from review platforms
- Replies in the reviewer's language (Tamil and Tanglish)
- Cross-week trend analysis and PDF reports
- Native-speaker review of the Tamil interface
- Larger human-reviewed evaluation of live model output across languages
- Configurable retention and data export per workspace
- A production deployment guide with HTTPS, managed PostgreSQL and monitoring
