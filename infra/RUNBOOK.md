# Unar operations runbook

Hosting is **local only**. No deployment target exists; nothing here deploys anywhere.

## Start

| Mode | Command (PowerShell, repo root) | URLs |
|---|---|---|
| Full stack in Docker | `docker compose -f infra/docker-compose.yml up --build -d` | Web http://localhost:8080 · API docs http://localhost:8000/docs |
| Dev (hot reload) | `powershell -ExecutionPolicy Bypass -File infra\dev.ps1` | Web http://localhost:5173 · API docs http://localhost:8000/docs |

Compose services: `db` (PostgreSQL 16, volume `unar-db`), `migrate` (one-off `alembic upgrade head`), `api` (uvicorn, health-checked), `worker` (`python -m app.worker`), `web` (nginx serving the SPA and proxying `/api` same-origin). Only `127.0.0.1` ports are published. If a port is taken, override it: `$env:UNAR_DB_PORT=55433; $env:UNAR_API_PORT=8001; $env:UNAR_WEB_PORT=8081` before `docker compose up` (PowerShell), or `infra\dev.ps1 -DbPort 55433`.

Recovery drill (2026-12-23, compose): worker killed at 80/500 rows with 20 leased; after `docker compose start worker` the job completed 500/500 with no duplicate results; leased rows resumed after the 120 s lease.

## Health

- Liveness `GET /health/live` → `{"status":"ok"}`
- Readiness `GET /health/ready` → `200` when the database answers `SELECT 1`, else `503`
- Progress of a job: `GET /api/v1/analyses/{id}/status` (`reconciled` must be true)

## Logs and telemetry

API logs one line per request: method, route template, status, duration, request ID. Worker logs job IDs, batch sizes and error codes only. Review text, cookies, tokens and API keys are never logged. `docker compose -f infra/docker-compose.yml logs -f api worker`.

## Recovery objectives (provisional, owner to confirm)

RPO 24 h (daily dump), RTO 1 h for the local stack. Analysis jobs themselves are crash-safe: each row is checkpointed; rows in flight hold a 120 s lease and are resumed by the next worker.

## Backup and restore

```powershell
# Backup
docker compose -f infra/docker-compose.yml exec -T db pg_dump -U unar -d unar -Fc > unar-backup.dump
# Restore into a disposable database first, verify, then swap
docker compose -f infra/docker-compose.yml exec -T db createdb -U unar unar_restore
Get-Content unar-backup.dump -Encoding Byte -ReadCount 0 | docker compose -f infra/docker-compose.yml exec -T db pg_restore -U unar -d unar_restore
```

Drilled on 2026-12-23 on a local PostgreSQL 16 container with synthetic data: the dump restored into a disposable database with matching row counts, and `/health/ready` returned 200 against it.

## Incidents

| Symptom | Action |
|---|---|
| Job stuck in `running` | Check `worker` is up. Rows with expired leases resume automatically; restart the worker. |
| Weekly report stays on "Insights are queued" or "Writing insights" | The worker runs report jobs. Check it is up. A job claimed three times without finishing is marked failed (`abandoned`); use **Retry** on the report page. Over `UNAR_AI_MAX_REPORT_COST_USD` the job fails with `cost_ceiling` and no call is made. |
| Many `needs_review` rows (`rate_limited`) | Live provider quota. Wait, then `POST /analyses/{id}/retry`. Lower `UNAR_AI_MAX_CONCURRENCY`. |
| `503 live_ai_disabled` | Expected until the owner enables live AI (see "Enabling live AI" below). The response lists every missing setting. |
| Database unreachable (`/health/ready` 503) | `docker compose ... up -d db`, check volume, restore from dump if corrupted. |

## Rollback

Application: rebuild the previous revision's images (`docker compose ... up --build -d`). Schema: `alembic downgrade -1` (only `0001_initial` exists; downgrading drops all data — back up first).

## Retention

The worker purges uploads, analyses, results and reports older than `UNAR_RETENTION_DAYS` (30, provisional) and expired sessions once per hour. `DELETE /api/v1/analyses/{id}` purges immediately.

## Enabling live AI (OpenAI gpt-4o-mini; Gemini optional)

Only after the owner approves the provider's data terms, the model and the spend. Demo mode always stays on the labelled fixture.

1. Dev (`infra\dev.ps1`): put the settings in `backend\.env` (git-ignored). Docker Compose: put them in `infra\.env` (git-ignored) or the PowerShell session; Compose passes them to api and worker.
2. OpenAI gpt-4o-mini (re-check the prices on OpenAI's pricing page, they are used by the cost ceiling):
   ```
   UNAR_AI_PROVIDER=openai
   UNAR_LIVE_AI_ENABLED=true
   OPENAI_API_KEY=<your key>
   UNAR_OPENAI_MODEL=gpt-4o-mini
   UNAR_AI_INPUT_USD_PER_MTOK=0.15
   UNAR_AI_OUTPUT_USD_PER_MTOK=0.60
   UNAR_AI_MAX_COST_USD=0.05
   ```
3. Restart the API and worker (or `docker compose ... up -d`). `GET /api/v1/sessions/me` reports `ai_mode: live` and `ai_provider: openai:<model>`; the UI badge shows "Live AI".
4. Start with the 20-row sample (`samples/unar-synthetic-20.csv`) and compare the provider's usage dashboard with the estimate; set a monthly budget limit in the provider console as a second safety net.
5. Cost controls: each invocation is priced worst-case before sending (every character counted as a token plus the full output allowance, times every allowed retry) and refused above `UNAR_AI_MAX_COST_USD` (review marked `needs_review`, error `cost_ceiling`, never retried). SDK retries are off; Unar retries at most `UNAR_AI_MAX_RETRIES` times. A timed-out attempt may still be billed by the provider.
6. Roll back: set `UNAR_LIVE_AI_ENABLED=false` (or `UNAR_AI_PROVIDER=fixture`) and restart; new batches then return `503 live_ai_disabled`.
