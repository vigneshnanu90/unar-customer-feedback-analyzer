# Unar (உணர்)

**AI-Powered Customer Feedback Analyzer**

ஆயிரம் கருத்துகள். ஆழமான புரிதல்.
*A thousand opinions. A deeper understanding.*

Unar helps restaurant teams in India make sense of hundreds of customer reviews from Google, Zomato, Swiggy and Amazon, written in English, Tamil or Tanglish. Upload a CSV and Unar classifies every review, flags the complaints that need a reply today, drafts a polite response for a human to check, and writes a weekly report whose numbers are calculated from your data, not by the AI model.

![Unar analytics dashboard showing review totals, sentiment split and topic chart](docs/images/dashboard.png)

---

## Contents

- [Quick Start](#quick-start)
- [Social Eagle Buildathon](#social-eagle-buildathon) ([submission summary](docs/buildathon-submission.md))
- [Buildathon Requirements and Verification](#buildathon-requirements-and-verification)
- [Stretch goals](#stretch-goals)
- [Key features](#key-features)
- [Screenshots](#screenshots)
- [Supported languages](#supported-languages)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [AI processing workflow](#ai-processing-workflow)
- [Project structure](#project-structure)
- [Detailed installation](#detailed-installation)
- [Configuration](#configuration)
- [Demo mode](#demo-mode)
- [Live AI configuration](#live-ai-configuration)
- [CSV input and analysis output](#csv-input-and-analysis-output)
- [API documentation](#api-documentation)
- [Testing and evaluation](#testing-and-evaluation)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)

---

## Quick Start

**Prerequisites:** Git and Docker with Docker Compose v2 (for example Docker Desktop). No API key is needed: the default configuration runs the free, offline demo classifier.

```bash
git clone https://github.com/vigneshnanu90/unar-customer-feedback-analyzer.git
cd unar-customer-feedback-analyzer
docker compose -f infra/docker-compose.yml up --build -d
```

The first run builds the images. Then:

1. **Check readiness:** `docker compose -f infra/docker-compose.yml ps` should show `api` as *healthy* and `migrate` as *exited (0)*. You can also open http://localhost:8000/health/ready, which returns `{"status":"ok","database":"ok"}`.
2. **Open the app** at **http://localhost:8080**. API docs are at http://localhost:8000/docs.
3. **Try the demo:** click **Explore the two-week demo** to see a week-over-week change and ask Unar about it, or upload `samples/unar-buildathon-demo.csv` from **Upload CSV**. The [demo guide](docs/demo-guide.md) (3–5 minutes, with a pre-demo checklist) walks through both.
4. **Stop:** `docker compose -f infra/docker-compose.yml down`. Your data stays in the `unar-db` volume.

If port 5432, 8000 or 8080 is already in use, set `UNAR_DB_PORT`, `UNAR_API_PORT` or `UNAR_WEB_PORT` before `up` (see [Deployment](docs/deployment.md#configuration)). For hot-reload development, see [Detailed installation](#detailed-installation).

## Social Eagle Buildathon

Unar (உணர்) implements the **ReviewLens: Customer Feedback Analyzer** use case from the Social Eagle AI Academy intermediate track (Track 1: Gen AI | LangChain; core skill: structured LLM output). A one-page summary for judges, with links to every piece of evidence, is in [docs/buildathon-submission.md](docs/buildathon-submission.md).

### Architecture decision

The reference implementation specifies a Streamlit web app. Unar instead uses React, TypeScript, FastAPI and PostgreSQL. This is an intentional engineering choice to support:

- persistent analysis history;
- background batch processing that survives restarts;
- interactive dashboards with drill-down;
- typed API contracts shared by backend and frontend;
- a bilingual English–Tamil interface.

The core of the use case is retained unchanged:

- LangChain LCEL chains (`ChatPromptTemplate | model`);
- Pydantic structured output via `with_structured_output()`;
- batched classification with `max_concurrency`;
- map-then-reduce weekly insights;
- pandas-based calculations;
- the specified CSV format and output fields.

## Buildathon Requirements and Verification

The use case defines six completion criteria. Here is how each is implemented and how it is verified.

| # | Requirement | Implementation | Verification evidence | Status |
|---|---|---|---|---|
| 1 | Processes a 200+ row CSV without crashing or timing out | A database-backed job queue with a worker that claims rows in batches of 20 (`FOR UPDATE SKIP LOCKED` plus a lease) and commits every row independently, so a crash resumes instead of restarting. Uploads accept up to 2,000 rows. See [`processing.py`](backend/app/services/processing.py). | [`test_analyses.py`](backend/tests/test_analyses.py): `test_500_rows_complete_without_duplicate_results` (500 rows, no duplicates) and `test_crash_mid_batch_resumes_unfinished_rows`. The 200-row demo dataset is processed in browser tests and in Docker Compose. | ✅ Automated, with the demo provider. Live-model throughput for 200+ rows has not been benchmarked. |
| 2 | Every review has all 6 fields, each from the allowed list | `ReviewAnalysis` uses `Literal` enums for sentiment, category, urgency and language, plus a length-checked summary and reply ([`schemas.py`](backend/app/ai/schemas.py)). Invalid output is retried (2 retries with backoff); reviews that still fail are marked **needs review**, kept out of the analysed counts, and can be retried from the UI ([`classify.py`](backend/app/ai/classify.py), [`runtime.py`](backend/app/ai/runtime.py)). | [`test_ai_chains.py`](backend/tests/test_ai_chains.py): `test_all_outputs_valid_and_review_id_not_in_prompt`, `test_retry_recovers_after_429_and_malformed_output`, `test_retry_exhaustion_marks_needs_review`. [`test_analyses.py`](backend/tests/test_analyses.py): `test_rate_limit_timeout_and_malformed_rows_become_needs_review_then_retry`. | ✅ Automated |
| 3 | Tamil and Tanglish reviews get a correct English summary | The prompt requires one English sentence for every language. A guardrail rejects any summary containing Tamil script or untranslated Tanglish, more than one sentence, or more than 40 words, and the output is retried ([`guards.py`](backend/app/ai/guards.py)). | Format checks: `test_golden_tamil_positive`, `test_golden_tanglish_extra_charge` and `test_language_detection` in [`test_ai_chains.py`](backend/tests/test_ai_chains.py). The 304-review multilingual benchmark in [`ai_eval.py`](tests/product/ai_eval.py) scores summary format per language ([details](docs/ai-evaluation.md)). | ⚠️ Partial. English, single-sentence format is checked automatically. Semantic accuracy has not been established: the benchmark's labels are provisional and no bilingual reviewer has scored summaries yet. |
| 4 | Report numbers exactly match the table, calculated in pandas | All counts, percentages and means come from pandas over stored rows ([`metrics.py`](backend/app/services/metrics.py), [`dashboard.py`](backend/app/services/dashboard.py), [`reports.py`](backend/app/services/reports.py)). The model writes only themes and actions that cite review IDs, and prose with invented numbers or unknown IDs is rejected. If the AI part fails, the verified numbers are still shown. | [`test_dashboard_reports.py`](backend/tests/test_dashboard_reports.py): `test_dashboard_complete_batch_reconciles_with_rows`, `test_weekly_report_numbers_and_references_verified`, `test_report_ai_failure_still_shows_verified_numbers`. | ✅ Automated |
| 5 | HIGH urgency filter works and the enriched CSV opens correctly in Excel | Urgent inbox and repeatable `urgency` filter ([`reviews.py`](backend/app/services/reviews.py), [`frontend/src/features/urgent`](frontend/src/features/urgent)). Export is UTF-8 with BOM, CRLF line endings and every field quoted; Tamil text is preserved; cells starting with `=`, `+`, `-`, `@`, tab or CR are prefixed with `'` (`export_csv` in [`reviews.py`](backend/app/services/reviews.py)). | [`test_reviews.py`](backend/tests/test_reviews.py): `test_high_inbox_and_resolution_never_change_urgency`, `test_combined_filters_match_manual_filtering`, `test_export_is_excel_safe_utf8_bom_with_tamil`, `test_export_preserves_tamil`. Browser tests in [`journeys.spec.ts`](tests/product/e2e/journeys.spec.ts) cover the urgent inbox and the downloaded file's BOM. | ✅ Automated. Opening the file manually in Microsoft Excel has not been verified. |
| 6 | API key loaded from a `.env` file, never hard-coded | Settings load from environment variables and `backend/.env` via pydantic-settings, with keys held as `SecretStr` ([`config.py`](backend/app/config.py)). [`.env.example`](backend/.env.example) ships blank keys. `.env` files are git-ignored and excluded from Docker images ([`.gitignore`](.gitignore), [`.dockerignore`](.dockerignore)). | Tests strip key variables and ignore `backend/.env` ([`conftest.py`](backend/tests/conftest.py)). A repository secret scan found no keys. | ✅ Verified |

See [Testing and evaluation](#testing-and-evaluation) for how to reproduce these checks.

## Stretch goals

The use case lists three optional stretch goals. All three are implemented.

- [x] **Week-over-week trend arrows**
  - **Implementation:** [Compare weeks](docs/comparisons.md) (`/compare`) and a dashboard toggle. Monday–Sunday weeks in India time, deduplicated across batches. Shares change in percentage points and counts change with a relative %. Each change shows an arrow, a signed change and a verdict word. The most improved and most deteriorated topic come from complaint share, with drill-down to the matching reviews. An optional AI explanation cites metric IDs and contains no numbers.
  - **Verification:** [`test_comparison.py`](backend/tests/test_comparison.py) (15 tests: zero denominators, pp vs relative change, deduplication, workspace isolation, low samples) and the browser journeys PR4-1 and PR4-2 in [`intelligence.spec.ts`](tests/product/e2e/intelligence.spec.ts).
  - **Status:** ✅ Automated
- [x] **Replies in the reviewer's language**
  - **Implementation:** [Suggested replies](docs/multilingual-replies.md) in English, Tamil or Tanglish, written on request and cached per review and language. Edits are stored separately, generation is single-flight, and language and no-refund-promise guardrails apply. Replies are never posted.
  - **Verification:** [`test_replies.py`](backend/tests/test_replies.py) (17 tests, including concurrent generation and Tamil/Tanglish guardrails) and journey PR4-3.
  - **Status:** ✅ Automated with the demo provider. Live-model reply quality in Tamil has not been reviewed by a native speaker.
- [x] **Automated email every Monday**
  - **Implementation:** a [weekly email](docs/scheduled-reports.md) at 09:00 India time covering the previous completed week, with an optional branded PDF (Tamil shaped correctly). It is off by default on both the server and the workspace, goes only to a verified recipient, and is rate-limited and queued exactly once. Retries back off, and an unknown outcome is never resent.
  - **Verification:** [`test_email_schedule.py`](backend/tests/test_email_schedule.py) (26 tests with the capture provider and a stub SMTP server; no real email is sent), [`test_pdf_report.py`](backend/tests/test_pdf_report.py) and journeys PR4-5 and PR4-7.
  - **Status:** ✅ Automated. Delivery through a real SMTP server has not been exercised.

Also added in this release: [aspect-based sentiment](docs/ai-insights.md#aspect-based-sentiment), [Ask Unar](docs/ai-insights.md#ask-unar) (read-only questions answered from verified numbers), filter chips with linkable drill-downs, and [demo scenarios](docs/ai-insights.md#demo-scenarios).

## Key features

| Area | What it does |
|---|---|
| CSV upload and validation | Columns `review_id, date, platform, rating, review_text` in any order; UTF-8 with or without BOM; up to 2 MB and 2,000 rows. Per-row exclusions with reasons, and a preview before anything is analysed. |
| Structured AI classification | Sentiment, category (`food_quality`, `delivery`, `price`, `staff`, `packaging`, `app`), urgency (`high`/`medium`/`low`), language, a one-sentence English summary and a suggested reply. |
| Weekly insights report | Monday–Sunday (India time). Up to three complaint themes, top praises and exactly three actions, each linked to supporting reviews, beside pandas-verified numbers. |
| Dashboard | Totals, mean rating, negative share, urgent counts and charts by sentiment, topic, platform, language and day. Chart segments drill into the matching reviews. |
| Urgent inbox | Open high-urgency complaints first, with a detail drawer, copy-only suggested reply and resolve/reopen. |
| Excel-safe export | UTF-8 BOM CSV with formula protection, optionally with aspect columns. |
| Compare weeks | Week-over-week measures in pp and stars with verdict words, most improved and most deteriorated topic, and drill-down to the week's reviews across batches ([details](docs/comparisons.md)). |
| Multilingual replies | Drafts in English, Tamil or Tanglish, written on request, editable and copy-only ([details](docs/multilingual-replies.md)). |
| PDF and weekly email | Branded PDF with correct Tamil shaping, and an opt-in Monday email to a verified recipient ([details](docs/scheduled-reports.md)). |
| Aspects | Several aspects per review with quoted evidence, aspect filters and analytics with stated denominators ([details](docs/ai-insights.md)). |
| Ask Unar | Questions in English, Tamil or Tanglish answered from verified figures; read-only, not stored ([details](docs/ai-insights.md#ask-unar)). |

**Beyond the baseline use case:**

- **Bilingual interface:** English and Tamil, with a header toggle that persists.
- **Tanglish understanding:** Tamil written in Latin script is detected and analysed.
- **Analysis history:** past batches can be reopened, failed rows retried, and batches deleted together with their data.
- **Background processing:** batches run in a separate worker with checkpointing, leases and automatic retries with backoff.
- **Failed-review recovery:** rows that exhaust retries become *needs review* and can be re-queued.
- **Urgency safety net:** multilingual policy signals in English, Tamil and Tanglish (illness and allergy, foreign objects, spoiled food, hygiene, tampered parcels, wrong or undelivered orders, abuse, refund and legal escalation) can raise urgency to *high* but never lower it. On the held-out evaluation split they catch 77% of HIGH cases with no false alarms ([evaluation](docs/ai-evaluation.md)). Each claim is read in its own clause, so a denied problem ("no glass in the food"), a refund that already arrived or an allergy note with no reported reaction does not raise a false alert. An allergy instruction reported as ignored still does.
- **Reply guardrails:** replies may not promise refunds, compensation or a time, or claim the restaurant did something. A reply may acknowledge a refund or resolution only when the customer's own review confirms it ([policy](docs/multilingual-replies.md#acknowledging-what-the-customer-confirmed)). Unar never posts replies.
- **Complete weekly reports:** every HIGH-urgency complaint is either cited by an AI theme or listed under "Additional critical complaints requiring attention". The list is computed from stored reviews and shown in the web report, PDF and email.
- **Review explorer:** full-text search plus combinable filters by date, platform, language, rating, category, urgency, sentiment and status.
- **Workspace isolation:** anonymous per-browser workspaces (httpOnly cookie); other workspaces' IDs return 404.
- **Configurable AI providers:**
  - deterministic demo provider (offline, free);
  - OpenAI `gpt-4o-mini`;
  - Google Gemini (optional).

  Live calls are capped by a worst-case cost ceiling.
- **Interactive demo mode:** a one-click synthetic dataset that is always labelled as demo results.
- **Typed API:** OpenAPI schema, interactive docs, and a generated TypeScript client.
- **Privacy defaults:** no review text or secrets in logs, plus a 30-day retention purge.
- **Product CI:** GitHub Actions runs backend, frontend and Compose checks on every push to `main` and on pull requests.

## Screenshots

| CSV upload and validation | Urgent inbox with review details |
|---|---|
| ![Upload page listing excluded rows with row numbers and reasons, and a preview of valid rows](docs/images/upload-validation.png) | ![Urgent inbox of high-urgency reviews with the detail drawer showing an AI summary and a suggested reply](docs/images/urgent-inbox-drawer.png) |

| Weekly report | Tamil interface |
|---|---|
| ![Weekly report with verified numbers, complaint themes, praises and three actions citing review IDs](docs/images/weekly-report.png) | ![Analytics dashboard displayed in Tamil](docs/images/dashboard-tamil.png) |

![Analysis history listing past batches with status, mode and actions](docs/images/history.png)

| Compare weeks | Suggested reply in Tamil |
|---|---|
| ![Week-over-week comparison naming delivery as most improved and packaging as most deteriorated, with changes in percentage points and verdict words](docs/images/compare-weeks.png) | ![Review drawer showing a packaging aspect with quoted Tamil evidence and a suggested reply drafted in Tamil](docs/images/multilingual-reply.png) |

| Ask Unar | Weekly email preview |
|---|---|
| ![Ask Unar answering a question about top complaints with verified figures, example reviews and a link to the matching reviews](docs/images/ask-unar.png) | ![Weekly email settings listing why sending is blocked, above a sandboxed preview of the report email](docs/images/weekly-email-settings.png) |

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
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI primitives, TanStack Query and Table, React Router, Recharts, Motion |
| Backend | Python 3.11+ (tested on 3.12), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, pandas |
| AI | LangChain (LCEL), `langchain-openai` (OpenAI `gpt-4o-mini`), optional `langchain-google-genai` (Gemini), deterministic demo provider |
| Database | PostgreSQL 16 (SQLite is used only by the backend unit tests) |
| Infrastructure | Docker Compose, nginx (serves the built SPA and proxies `/api`), GitHub Actions |
| Testing | pytest, Vitest, Testing Library, Playwright with axe-core, ruff, mypy, ESLint |

## Architecture

Unar is a modular monolith: one API, one resumable worker, one database and one single-page app.

```mermaid
flowchart LR
    U[Browser<br/>React SPA] -->|/api/v1 + session cookie| W[nginx<br/>static SPA + reverse proxy]
    W --> A[FastAPI API<br/>validation, triage, dashboard, reports, export]
    A <--> D[(PostgreSQL 16)]
    K[Worker<br/>python -m app.worker] <--> D
    K -->|chain 1: classify reviews| P{AI provider}
    A -->|chain 2: weekly insights| P
    P --> F[Demo provider<br/>offline, free]
    P --> O[OpenAI gpt-4o-mini<br/>live, opt-in]
    P --> G[Google Gemini<br/>live, optional]
```

In development, the Vite dev server takes nginx's place, and the worker can run inside the API process (`UNAR_INLINE_WORKER=true`).

More detail: [architecture overview](docs/architecture/overview.md) (decisions, data flow, permissions) · [product brief](docs/product/brief.md) · [design system](design/design-system.md).

## AI processing workflow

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
    loop batches of 20 rows, up to 5 concurrent calls
        WK->>DB: claim rows (FOR UPDATE SKIP LOCKED + lease)
        WK->>AI: chain 1: classify (review text delimited as untrusted data)
        AI-->>WK: structured ReviewAnalysis
        WK->>WK: schema check, guardrails, urgency safety net
        WK->>DB: commit each row, or needs_review after retries
    end
    UI->>API: GET /analyses/{id}/report?week_start=…
    API->>API: pandas computes every number (read-only, no model call)
    API-->>UI: verified numbers + insights status
    UI->>API: POST /analyses/{id}/report/insights (202, idempotent)
    API->>DB: queue a report job for this week's data
    WK->>DB: claim the job (lease + claim token)
    WK->>AI: chain 2: themes + actions citing review IDs only
    WK->>WK: reject unknown IDs and invented numbers
    WK->>DB: publish only if it still owns the job
    UI->>API: poll GET until ready, then show grounded prose
```

**Chain 1, classification** ([`classify.py`](backend/app/ai/classify.py))
- Runs `ChatPromptTemplate | structured model` over each batch with `batch_as_completed` and `max_concurrency` (default 5), saving each review as soon as it finishes.
- Each attempt times out after 30 s, and failures get 2 retries with exponential backoff.

**Chain 2, weekly insights** ([`insights.py`](backend/app/ai/insights.py))
- Works on compact items (ID, sentiment, category, urgency, summary), at most 80 per call, and merges the chunks.

**Prompt-injection defence**
- Review text is delimited and declared untrusted, and the model has no tools.
- Review IDs are never taken from model output.

## Project structure

```
unar-customer-feedback-analyzer/
├── backend/                 FastAPI application
│   ├── app/
│   │   ├── ai/              LangChain chains, prompts, providers, guardrails, demo classifier
│   │   ├── auth/            anonymous session cookie and workspace resolution
│   │   ├── models/          SQLAlchemy ORM models
│   │   ├── routers/         /api/v1 routes
│   │   ├── schemas/         Pydantic request/response models
│   │   ├── services/        CSV validation, processing, dashboard, reports, export, retention
│   │   ├── config.py        settings from environment / backend/.env
│   │   ├── main.py          application factory
│   │   └── worker.py        background worker entry point
│   ├── alembic/             database migrations
│   ├── scripts/             export_openapi.py
│   ├── tests/               pytest suite
│   └── requirements*.txt / requirements.lock
├── frontend/                React + Vite single-page app (src/api, components, features, i18n)
├── contracts/               API contract (api.md) and generated OpenAPI schema
├── design/                  design system, tokens and brand mark
├── docs/                    setup, configuration, testing, API, deployment, architecture, product, images
├── infra/                   Dockerfiles, docker-compose.yml, nginx.conf, dev.ps1, RUNBOOK.md
├── samples/                 synthetic review CSVs and their generator
├── tests/product/           Playwright journeys and the AI evaluation script
└── .github/workflows/       product CI
```

## Detailed installation

**Prerequisites:** Python 3.11+ (3.12 recommended), Node.js 20+ with npm (CI uses Node 24), PostgreSQL 16 (easiest through Docker), and Git.

**Windows, one command.** [`infra/dev.ps1`](infra/dev.ps1) starts PostgreSQL in Docker, installs dependencies, creates `backend/.env` from the example, runs migrations, and opens the API (with the inline worker) and the Vite dev server:

```powershell
powershell -ExecutionPolicy Bypass -File infra\dev.ps1               # add -DbPort 55433 if 5432 is taken
powershell -ExecutionPolicy Bypass -File infra\dev.ps1 -SkipInstall  # later runs
```

Then open http://localhost:5173 (API docs at http://localhost:8000/docs).

**Any OS, step by step:**

```bash
docker compose -f infra/docker-compose.yml up -d db       # PostgreSQL only

cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env                                      # Windows: copy .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# in a second terminal
cd frontend
npm ci
npm run dev                                               # http://localhost:5173
```

With `UNAR_INLINE_WORKER=true` (set in `.env.example`), the worker runs inside the API. To run it separately, set it to `false` and start `python -m app.worker` from `backend/`. Ports, platform notes and verification steps are in [docs/setup.md](docs/setup.md).

### Dependency files

| File | Purpose | Used by |
|---|---|---|
| [`backend/requirements.txt`](backend/requirements.txt) | Direct dependencies with minimum versions (runtime plus `pytest` and `httpx`); the source the lock is resolved from | Editing dependencies |
| [`backend/requirements.lock`](backend/requirements.lock) | Fully pinned resolution of `requirements.txt` for reproducible installs | Dockerfile, `dev.ps1`, CI, manual setup |
| [`backend/requirements-dev.txt`](backend/requirements-dev.txt) | Lint, type-check and coverage tools (ruff, mypy, pytest-cov, coverage) | CI and local quality checks |
| [`frontend/package-lock.json`](frontend/package-lock.json) | Pinned Node dependencies; install with `npm ci` | Dockerfile, `dev.ps1`, CI |

| Task | Command |
|---|---|
| Run the backend | `pip install -r requirements.lock` |
| Run backend tests and checks | `pip install -r requirements.lock -r requirements-dev.txt` |
| Frontend development | `npm ci`, then `npm run dev` |
| Production frontend build | `npm ci`, then `npm run build` (output in `frontend/dist`) |

## Configuration

Backend settings come from environment variables and `backend/.env` (git-ignored); copy [`backend/.env.example`](backend/.env.example) to start. The most important settings:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://unar:unar@localhost:5432/unar` | Database connection |
| `UNAR_AI_PROVIDER` | `fixture` | `fixture` (demo), `openai` or `gemini` |
| `UNAR_LIVE_AI_ENABLED` | `false` | Must be `true` for any live provider |
| `OPENAI_API_KEY` / `UNAR_OPENAI_MODEL` | — / `gpt-4o-mini` | OpenAI credentials and model |
| `UNAR_AI_MAX_COST_USD` | `0.05` | Worst-case cost ceiling per model invocation, retries included |
| `UNAR_AI_MAX_REPORT_COST_USD` | `0.25` | Worst-case cost ceiling for one weekly report's AI insights |
| `UNAR_AI_MAX_RUN_COST_USD` | `1.00` | Worst-case cost ceiling for one whole live analysis or live evaluation run |
| `UNAR_INLINE_WORKER` | `false` (`true` in `.env.example`) | Run the worker inside the API process |
| `UNAR_EMAIL_PROVIDER` | `disabled` | `disabled`, `capture` (writes files, sends nothing) or `smtp` |
| `UNAR_SCHEDULED_EMAIL_ENABLED` | `false` | Allow automatic Monday report emails |

Every setting, with defaults and Docker Compose notes: [docs/configuration.md](docs/configuration.md).

## Demo mode

Click **Explore the two-week demo** on the start page. Unar loads invented reviews for 7–20 Dec 2026, in which delivery improves and packaging complaints rise, and opens the week comparison. They are analysed by the **built-in demo analyser**, deterministic policy rules for English, Tamil and Tanglish (called the `fixture` provider in configuration and code).

- **No API key is needed**; it works offline and costs nothing.
- The demo always uses the demo analyser, even when live AI is enabled.
- Results are labelled "Demo · sample analysis, not live AI" throughout the interface.
- **Demo scenarios** on the start page load the other sets, for example 200 mixed reviews, Tamil and Tanglish reviews or urgent complaints, for trying aspects, replies and the urgent inbox ([list](docs/ai-insights.md#demo-scenarios)).
- [`samples/unar-buildathon-demo.csv`](samples/unar-buildathon-demo.csv) has 36 reviews to upload live during a demonstration. They are not part of any evaluation set. See the [demo guide](docs/demo-guide.md).

With the default configuration, uploaded CSVs are also analysed by the demo provider. It is designed for demonstrations, not as a substitute for a live model.

## Live AI configuration

Live analysis is **off by default**. It sends review text to the provider and incurs usage charges.

```dotenv
# backend/.env (or infra/.env / your shell for Docker Compose)
UNAR_AI_PROVIDER=openai
UNAR_LIVE_AI_ENABLED=true
OPENAI_API_KEY=<your key>
UNAR_OPENAI_MODEL=gpt-4o-mini
UNAR_AI_INPUT_USD_PER_MTOK=0.15     # check current prices on OpenAI's pricing page
UNAR_AI_OUTPUT_USD_PER_MTOK=0.60
UNAR_AI_MAX_COST_USD=0.05
```

After restarting the API and worker, the interface shows a **Live AI** badge and `GET /api/v1/sessions/me` reports `ai_mode: live`.

**Safeguards**
- **Missing settings:** starting an analysis returns `503 live_ai_disabled` and lists what is missing.
- **Cost ceiling:** every call is priced worst-case before sending. Calls above the ceiling are refused with `cost_ceiling` and are not retried.
- **Run ceiling:** a live analysis whose reviews could cost more than `UNAR_AI_MAX_RUN_COST_USD` in the worst case is refused before it starts. A call is also refused when the model's prices are not configured.

**Other options**
- **Gemini:** set `UNAR_AI_PROVIDER=gemini`, plus `GOOGLE_API_KEY`, `UNAR_GEMINI_MODEL`, `UNAR_GEMINI_REGION` and that model's prices.
- **Roll back:** set `UNAR_LIVE_AI_ENABLED=false` and restart.

More in the [operations runbook](infra/RUNBOOK.md#enabling-live-ai-openai-gpt-4o-mini-gemini-optional).

## CSV input and analysis output

**Input:** a header `review_id,date,platform,rating,review_text` (order free, case-insensitive; extra columns are reported and ignored).
- `date` is `YYYY-MM-DD`, `rating` is an integer from 1 to 5, and text can be up to 5,000 characters.
- Files can be up to 2 MB and 2,000 rows.

```csv
review_id,date,platform,rating,review_text
UNR-20-0002,2026-12-14,Google,5,"Saapadu semma taste, romba nalla irundhuchu!"
UNR-20-0005,2026-12-14,Zomato,3,"Food was okay, nothing special. The biryani was average."
UNR-20-0010,2026-12-17,Swiggy,1,தவறான ஆர்டர் வந்தது.
```

**Sample files** in [`samples/`](samples/), all synthetic:

| File | Use |
|---|---|
| `unar-synthetic-20.csv` | Quick first test |
| `unar-manual-30.csv` | Hand-written manual test set |
| `unar-synthetic-200.csv` | Demo dataset |
| `unar-synthetic-500.csv` | Volume testing |
| `invalid-*.csv` | Validation edge cases |

Regenerate the synthetic sets with `python samples/generate_samples.py`.

**Output per review:** example from the demo provider for `Staff romba rude ah pesunanga, thittinaanga.` (1★):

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

The **CSV export** adds `sentiment, category, urgency, language, summary, suggested_reply, status` to the original columns. The **weekly report** combines verified numbers with AI-written themes and actions that cite review IDs. If the AI output fails validation, the report shows the numbers with the notice "Insights could not be generated and verified. The numbers are still exact."

## API documentation

- Interactive docs: http://localhost:8000/docs · OpenAPI JSON: http://localhost:8000/openapi.json
- Contract, conventions and error codes: [`contracts/api.md`](contracts/api.md) · committed schema: [`contracts/openapi.json`](contracts/openapi.json)
- `curl` walkthrough from upload to export: [docs/api.md](docs/api.md)

All routes are under `/api/v1` and use the `unar_session` cookie created by `POST /api/v1/sessions`. Health probes: `GET /health/live` and `GET /health/ready`.

## Testing and evaluation

| Category | What it covers | Command |
|---|---|---|
| Backend tests | API, validation, processing, retries, isolation, dashboard and report maths, export, AI chains with scripted providers | `cd backend && python -m pytest tests -q --cov=app` |
| Frontend tests and checks | Components, filters, i18n, motion; TypeScript; ESLint; production build | `cd frontend && npm test && npm run typecheck && npm run lint && npm run build` |
| Browser end-to-end | 20 user journeys (including the customer-intelligence journeys PR4-1 to PR4-8) on desktop and mobile, plus 5-width responsive sweeps in English and Tamil, with axe accessibility checks | `cd frontend && npx playwright test` |
| Demo-provider evaluation | 304-review synthetic English/Tamil/Tanglish benchmark plus guardrail cases, metrics per language ([details](docs/ai-evaluation.md); offline, free) | `python tests/product/ai_eval.py` |
| Live AI verification | 30 synthetic smoke reviews through the configured live model and the application (**paid**, opt-in). Initial run (PR #6): 27 of 30 usable. Post-fix run (PR #7): 30 of 30 usable; its gate **failed** on one accepted reply. PR #8: 30 of 30 usable, gate **WARNING** (passes), but one summary reversed a denial. PR #9: 30 of 30 usable (27 native model outputs, 3 safe replies); sentiment, category and language 100%; urgency 96.7%; HIGH recall and precision 11/11; no accepted unsupported claim; gate **WARNING** (passes). The harder 33-case meaning set and the new 48-case multilingual challenge set fail the smoke thresholds (urgency 78.8% and 83.3%), with every failure documented. Synthetic reviews only, no human review ([details](docs/live-ai-verification.md)). Plan it first with `--dry-run`, which sends nothing | `python tests/product/ai_eval.py --live --dry-run --dataset smoke` |

No automated test calls a paid provider. Human-reviewed multilingual evaluation has not been done yet. Prerequisites, database settings and what each layer does and does not prove are in [docs/testing.md](docs/testing.md).

The [product CI workflow](.github/workflows/product.yml) runs the backend suite on PostgreSQL, plus migrations, lint, type checks, the offline AI evaluation, contract consistency, the frontend checks and Compose validation, on every push to `main` and on pull requests.

## Deployment

Unar ships a Docker Compose stack for local or self-managed hosting; no hosted instance is provided. See [docs/deployment.md](docs/deployment.md) for images, configuration and hardening before exposing it beyond localhost, and the [operations runbook](infra/RUNBOOK.md) for health checks, backups, incidents and rollback.

## Troubleshooting

| Problem | Fix |
|---|---|
| A port is already in use | Set `UNAR_DB_PORT`, `UNAR_API_PORT` or `UNAR_WEB_PORT` before `docker compose up`, or run `infra\dev.ps1 -DbPort 55433`. |
| `/health/ready` returns 503 | The database is unreachable. Start it and check `DATABASE_URL`. |
| Analysis returns `503 live_ai_disabled` | Live AI is selected but incomplete. The response lists the missing settings, or set `UNAR_AI_PROVIDER=fixture`. |
| A job stays `running` | No worker is running. Set `UNAR_INLINE_WORKER=true` or start `python -m app.worker`. Rows held by a crashed worker resume after the 120 s lease. |
| Many reviews are `needs_review` | Provider rate limits, timeouts or `cost_ceiling`. Use **Retry failed rows**, or lower `UNAR_AI_MAX_CONCURRENCY`. |
| Upload rejected with `invalid_csv` | Check header names, UTF-8 encoding and that the file has data rows; the error lists each problem. |
| Frontend shows network errors in dev | Make sure the API is on port 8000, or set `UNAR_API_URL` before `npm run dev`. |
| PowerShell blocks `dev.ps1` | Run it with `powershell -ExecutionPolicy Bypass -File infra\dev.ps1`. |

## Known limitations

- **No user accounts.** Each browser gets an anonymous workspace; there is no sign-in, sharing or roles.
- **CSV import only.** There are no platform integrations, and replies are drafted, never posted.
- **English summaries.** Summaries are in English for every review. Suggested replies can be drafted in English, Tamil or Tanglish.
- **Email** has been tested with the capture provider and a stub SMTP server only. Delivery through a real mail server, and spam-filter behaviour, have not been verified.
- **Reviews analysed before this release** have no aspects and are not re-analysed automatically, to avoid extra AI cost.
- **Tamil interface strings** are machine-drafted and await native-speaker review.
- **The demo provider** is rule-based and intended for demonstrations.
- **Live-model quality** has been evaluated only on synthetic sets (30 smoke, 33 meaning and 48 challenge reviews), with no bilingual human review of outputs. On the two harder sets the live model's urgency and category accuracy fall short of the smoke thresholds.
- **Summary checks** read the foreign objects, food states and refund wording they list, in English, Tamil and Tanglish. A paraphrase outside that vocabulary can pass them.
- **Excel compatibility** of the export is tested automatically, not by opening it in Microsoft Excel.
- **Retention** defaults to 30 days and purges data permanently.
- **End-to-end tests** expect Microsoft Edge to be installed.
- **No hosted deployment** is provided.

## Roadmap

Planned enhancements; none of these are implemented yet:

- Larger, human-reviewed multilingual evaluation datasets, including Tamil and Tanglish reply quality
- Opt-in re-analysis of older batches for aspects, with a cost estimate first
- Team workspaces with sign-in and roles
