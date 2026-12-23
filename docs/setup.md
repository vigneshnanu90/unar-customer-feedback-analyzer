# Local setup

This page expands on the README's [Quick Start](../README.md#quick-start) and [Detailed installation](../README.md#detailed-installation) with ports, platform notes and verification steps. All settings are listed in [configuration.md](configuration.md).

## Ports used

| Port | What | Override |
|---|---|---|
| 5432 | PostgreSQL (Compose `db`) | `UNAR_DB_PORT`, or `infra\dev.ps1 -DbPort <port>` |
| 8000 | FastAPI API | uvicorn `--port`; Compose `UNAR_API_PORT` |
| 5173 | Vite dev server | `npm run dev -- --port <port>` (then set `UNAR_FRONTEND_ORIGIN`) |
| 8080 | nginx web container (Compose) | `UNAR_WEB_PORT` |
| 8010 / 5174 | API / web started by Playwright | `frontend/playwright.config.ts` |

## Windows (PowerShell)

`infra\dev.ps1` performs every step:

1. Starts the Compose `db` service and waits for `pg_isready`.
2. Unless `-SkipInstall` is passed, creates `backend\.venv`, installs `requirements.lock` and runs `npm ci` in `frontend`.
3. Copies `backend\.env.example` to `backend\.env` if it does not exist (demo mode, live AI off).
4. Runs `alembic upgrade head`.
5. Opens two windows: the API with `UNAR_INLINE_WORKER=true` on port 8000, and `npm run dev` on port 5173.

With `-DbPort`, the script sets `DATABASE_URL` for that session so it overrides the value in `backend\.env`.

Stop: close both windows, then run `docker compose -f infra\docker-compose.yml stop db`.

## macOS / Linux

```bash
docker compose -f infra/docker-compose.yml up -d db

cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# second terminal
cd frontend && npm ci && npm run dev
```

If PostgreSQL runs on another port, edit `DATABASE_URL` in `backend/.env`, for example `postgresql+psycopg://unar:unar-local-only@localhost:55433/unar`.

## Verify the installation

```bash
curl http://127.0.0.1:8000/health/live     # {"status":"ok"}
curl http://127.0.0.1:8000/health/ready    # {"status":"ok","database":"ok"}
```

Open http://localhost:5173, choose **Explore the two-week demo**, and wait for the demo reviews to finish analysing. Then upload `samples/unar-synthetic-20.csv` from **Upload CSV**.

## Running the worker separately

The inline worker is convenient for development. To mirror the Compose layout, set `UNAR_INLINE_WORKER=false` in `backend/.env`, then run the API and, in another terminal:

```bash
cd backend && python -m app.worker
```

Several workers can run at once: rows are claimed with `FOR UPDATE SKIP LOCKED` and a lease.

## Database migrations

```bash
cd backend
python -m alembic upgrade head      # apply
python -m alembic downgrade base    # drop the schema (destroys data)
python -m alembic history
```

## Regenerating the API client

After changing API schemas:

```bash
python backend/scripts/export_openapi.py   # writes contracts/openapi.json
cd frontend && npm run gen:api             # writes src/api/schema.ts
```
