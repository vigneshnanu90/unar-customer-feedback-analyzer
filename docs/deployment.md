# Deployment

Unar ships a Docker Compose stack for local or self-managed hosting. No hosted instance or cloud deployment is provided. For day-two operations (health, logs, backups, incidents, rollback, retention), see the [operations runbook](../infra/RUNBOOK.md).

## Images

| Image | Dockerfile | Notes |
|---|---|---|
| Backend (used by `migrate`, `api`, `worker`) | [`infra/backend.Dockerfile`](../infra/backend.Dockerfile) | Python 3.12 slim, multi-stage, dependencies from `requirements.lock`, non-root user, includes the demo dataset |
| Web | [`infra/frontend.Dockerfile`](../infra/frontend.Dockerfile) | Builds the SPA with Node 24 from `package-lock.json` and serves it with unprivileged nginx |

The build context is the repository root. [`.dockerignore`](../.dockerignore) keeps `.env` files, virtual environments, `node_modules` and generated reports out of every image.

## Configuration

Compose passes AI and database settings to `migrate`, `api` and `worker`, and email settings to `api` and `worker` only, from your shell or from `infra/.env` (git-ignored; Compose reads `.env` next to the Compose file):

```dotenv
# infra/.env (example)
UNAR_DB_PASSWORD=change-me
UNAR_AI_PROVIDER=fixture
UNAR_LIVE_AI_ENABLED=false
# For live AI, see the README section "Live AI configuration":
# OPENAI_API_KEY=...
# UNAR_AI_INPUT_USD_PER_MTOK=0.15
# UNAR_AI_OUTPUT_USD_PER_MTOK=0.60
# UNAR_AI_MAX_RUN_COST_USD=1.00     # ceiling for one whole live analysis, checked before it starts
# Email is off unless you choose a provider; see docs/scheduled-reports.md ("With Docker Compose"):
# UNAR_EMAIL_PROVIDER=capture
# UNAR_EMAIL_FROM=reports@example.test
```

Email defaults: `UNAR_EMAIL_PROVIDER=disabled` and `UNAR_SCHEDULED_EMAIL_ENABLED=false`, so a fresh stack sends nothing. In capture mode, messages are written to the `unar-mail` volume (`/data/mail` in `api` and `worker`). `docker compose -f infra/docker-compose.yml logs worker | grep "email:"` shows whether email is ready.

Host ports: `UNAR_DB_PORT` (5432), `UNAR_API_PORT` (8000), `UNAR_WEB_PORT` (8080). All are bound to `127.0.0.1`. Every setting is listed in [configuration.md](configuration.md).

## Start, update, stop

```bash
docker compose -f infra/docker-compose.yml up --build -d     # build and start everything
docker compose -f infra/docker-compose.yml ps                # status and health
docker compose -f infra/docker-compose.yml logs -f api worker
docker compose -f infra/docker-compose.yml down              # stop (keeps the unar-db and unar-mail volumes)
```

Start-up order is enforced: `db` must be healthy, then `migrate` runs `alembic upgrade head` once, then `api` and `worker` start, and `web` waits for a healthy `api`.

## nginx

[`infra/nginx.conf`](../infra/nginx.conf) serves the SPA with history fallback, proxies `/api` and `/health` to the API on the same origin, enables gzip, sets a strict Content-Security-Policy and other security headers, and rate-limits session creation and uploads.

## Before exposing Unar beyond localhost

The Compose stack is configured for a single trusted machine. Before serving it to other people:

- Put it behind HTTPS and set `UNAR_COOKIE_SECURE=true` and `UNAR_FRONTEND_ORIGIN` to the public origin.
- Replace the default database password (`UNAR_DB_PASSWORD`) and keep the database off the public network.
- Decide on identity: Unar has anonymous workspaces only, with no sign-in.
- Confirm the retention period (`UNAR_RETENTION_DAYS`) and schedule database backups (see the runbook).
- If live AI is enabled, review the provider's data-processing terms and set a provider-side budget limit.
