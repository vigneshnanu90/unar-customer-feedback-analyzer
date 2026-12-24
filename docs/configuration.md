# Configuration

Backend settings are defined in [`backend/app/config.py`](../backend/app/config.py) and read from the process environment and from `backend/.env` (git-ignored). Process environment variables take precedence. Start from [`backend/.env.example`](../backend/.env.example). Blank numeric values fall back to the defaults below.

## Settings

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://unar:unar@localhost:5432/unar` | SQLAlchemy URL (`.env.example` uses the Compose password `unar-local-only`) |
| `UNAR_FRONTEND_ORIGIN` | `http://localhost:5173` | Allowed CORS origin |
| `UNAR_COOKIE_SECURE` | `false` | Set `true` when served over HTTPS |
| `UNAR_INLINE_WORKER` | `false` (`true` in `.env.example`) | Run the worker inside the API process |
| `UNAR_WORKER_POLL_SECONDS` | `1` | Worker polling interval |
| `UNAR_LEASE_SECONDS` | `120` | How long a worker holds a claimed row before another may resume it |
| `UNAR_RETENTION_DAYS` | `30` | Uploads and analyses older than this are purged hourly |
| `UNAR_SESSION_DAYS` | `30` | Session cookie lifetime |
| `UNAR_MAX_UPLOAD_BYTES` | `2097152` | Upload size limit (2 MB) |
| `UNAR_MAX_UPLOAD_ROWS` | `2000` | Upload row limit |
| `UNAR_SAMPLES_DIR` | `samples/` at the repository root | Folder containing the demo dataset |
| `UNAR_DEMO_DATASET` | `unar-synthetic-200.csv` | File used by the "200 mixed reviews" demo scenario (the `standard` dataset) |

### AI provider

| Variable | Default | Purpose |
|---|---|---|
| `UNAR_AI_PROVIDER` | `fixture` | `fixture` (demo), `openai` or `gemini` |
| `UNAR_LIVE_AI_ENABLED` | `false` | Must be `true` before any live provider is used |
| `OPENAI_API_KEY` | — | OpenAI key (secret) |
| `UNAR_OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model |
| `UNAR_OPENAI_BASE_URL` | — | Optional alternative endpoint, for example a data-residency URL |
| `GOOGLE_API_KEY` | — | Gemini key (secret) |
| `UNAR_GEMINI_MODEL` | — | Gemini model |
| `UNAR_GEMINI_REGION` | — | Gemini region (required for Gemini) |
| `UNAR_AI_INPUT_USD_PER_MTOK` | `0` | Model input price, USD per million tokens (required for live mode) |
| `UNAR_AI_OUTPUT_USD_PER_MTOK` | `0` | Model output price, USD per million tokens (required for live mode) |
| `UNAR_AI_MAX_COST_USD` | `0.05` | Worst-case cost ceiling per model invocation, retries included |
| `UNAR_AI_MAX_RUN_COST_USD` | `1.00` | Worst-case ceiling for one whole live run. A live analysis whose reviews could cost more (every retry included) is refused before it starts (`422 cost_ceiling`), and so is retrying failed rows above it. The live evaluation reserves every request, retries included, against it |
| `UNAR_AI_MAX_REPORT_COST_USD` | `0.25` | Worst-case ceiling for one weekly report's AI insights, all chunks and retries together. A report over it is not sent (`ai_unavailable`, error `cost_ceiling`); its verified numbers are still shown |
| `UNAR_AI_MAX_OUTPUT_TOKENS` | `800` | Output token allowance |
| `UNAR_AI_TEMPERATURE` | `0` | Blank omits the parameter (some models reject it) |
| `UNAR_AI_BATCH_SIZE` | `20` | Rows claimed per worker batch |
| `UNAR_AI_MAX_CONCURRENCY` | `5` | Parallel model calls per batch |
| `UNAR_AI_TIMEOUT_SECONDS` | `30` | Timeout per attempt |
| `UNAR_AI_MAX_RETRIES` | `2` | Retries after the first attempt |
| `UNAR_AI_BACKOFF_SECONDS` | `1` | Base for exponential backoff |

A live provider is used only when `UNAR_LIVE_AI_ENABLED=true` and its key, model (plus region for Gemini), both prices, a positive cost ceiling and a positive output allowance are set. Otherwise starting an analysis of an uploaded CSV returns `503 live_ai_disabled`, listing what is missing. The demo is unaffected.

## Docker Compose

[`infra/docker-compose.yml`](../infra/docker-compose.yml) sets `DATABASE_URL` and `UNAR_FRONTEND_ORIGIN` itself and passes the AI variables above from your shell or from `infra/.env` (git-ignored). Compose-only variables:

| Variable | Default | Purpose |
|---|---|---|
| `UNAR_DB_PASSWORD` | `unar-local-only` | PostgreSQL password for the `db` service |
| `UNAR_DB_PORT` | `5432` | Host port for PostgreSQL |
| `UNAR_API_PORT` | `8000` | Host port for the API |
| `UNAR_WEB_PORT` | `8080` | Host port for the web app |

## Frontend

| Variable | Default | Purpose |
|---|---|---|
| `UNAR_API_URL` | `http://127.0.0.1:8000` | Where the Vite dev server proxies `/api`, `/health` and `/docs` |
| `UNAR_E2E_DATABASE_URL` | `postgresql+psycopg://unar:unar@localhost:55432/unar_e2e` | Database used by Playwright's API server |

## Secrets

- Put keys only in `backend/.env` or `infra/.env`; both are git-ignored and excluded from Docker build contexts by [`.dockerignore`](../.dockerignore).
- Keys are held as `SecretStr`, and request logs never contain keys, cookies or review text.
- The backend tests remove key variables and ignore `backend/.env`, so they can never make a paid call.

### Email (weekly reports)

Email is disabled by default. Full behaviour and safety rules: [scheduled-reports.md](scheduled-reports.md).

| Variable | Default | Purpose |
|---|---|---|
| `UNAR_EMAIL_PROVIDER` | `disabled` | `disabled`, `capture` (writes `.eml` files, sends nothing) or `smtp` |
| `UNAR_EMAIL_FROM` | — | Sender address |
| `UNAR_EMAIL_CAPTURE_DIR` | `.runs/mail` | Output folder for the capture provider |
| `UNAR_SMTP_HOST`, `UNAR_SMTP_PORT` | —, `587` | SMTP server |
| `UNAR_SMTP_USERNAME`, `UNAR_SMTP_PASSWORD` | — | SMTP login (secret) |
| `UNAR_SMTP_SECURITY` | `starttls` | `starttls` or `ssl` |
| `UNAR_SMTP_TIMEOUT_SECONDS` | `15` | Connection timeout |
| `UNAR_SCHEDULED_EMAIL_ENABLED` | `false` | Allow automatic Monday sends |
| `UNAR_EMAIL_VERIFICATION_PER_HOUR` | `3` | Verification codes per workspace per hour |
| `UNAR_EMAIL_MANUAL_PER_DAY` | `5` | Manual sends per workspace per day |
| `UNAR_EMAIL_RECIPIENT_PER_DAY` | `10` | Messages per address per day across workspaces |
| `UNAR_PUBLIC_APP_URL` | `UNAR_FRONTEND_ORIGIN` | Base URL for links in emails |
