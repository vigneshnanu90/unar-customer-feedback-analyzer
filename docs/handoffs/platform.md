# Task handoff — platform

- Run `f1a8e542aa661ae6`, task `platform`, role platform (sequential, main session), 2026-12-22, acceptance: CI/recovery support for AC-1…AC-6
- Inputs: `docs/handoffs/architecture.md`, `docs/architecture/overview.md`
- Scope `infra/`, `.github/workflows/product.yml`. Agreed extra path: `backend/.env.example` (names only; delivered but not attached to the record because the planner refuses `.env*` files as evidence).
- Changed: `infra/docker-compose.yml`, `infra/backend.Dockerfile`, `infra/frontend.Dockerfile`, `infra/nginx.conf`, `infra/dev.ps1`, `infra/RUNBOOK.md`, `backend/.env.example`, `.github/workflows/product.yml`.

## Decisions

- Multi-stage images from lockfiles, non-root users (`unar` uid 10001, `nginx-unprivileged`), health checks, no secrets in layers (all secrets via environment; compose defaults are local-only placeholders).
- Separate one-off `migrate` service; API and worker wait for it. Worker is its own service in Docker; `UNAR_INLINE_WORKER=true` only for the Windows dev script.
- nginx proxies `/api`, `/health`, `/docs`, `/openapi.json` to the API so the browser stays same-origin (first-party cookie, no CORS in Docker). Ports bound to `127.0.0.1`.
- CI (`product.yml`) is separate from the framework's `template.yml`: PostgreSQL service, migration up/down, backend pytest, frontend `npm ci`/typecheck/test/build, `docker compose config`. It never deploys. It has not run on GitHub (no push authorized).

## Update 2026-12-23 (during integrate)

- Host ports are overridable: `UNAR_DB_PORT` (5432), `UNAR_API_PORT` (8000), `UNAR_WEB_PORT` (8080); `UNAR_FRONTEND_ORIGIN` follows the web port. `infra/dev.ps1 -DbPort <n>` for machines where 5432 is taken (found on this machine: another project's PostgreSQL holds 5432).
- Image builds and the compose smoke test passed in `integrate` (see `docs/handoffs/integrate.md`).

## Tests

- `docker compose -f infra/docker-compose.yml config --quiet` → OK (repo root, 2026-12-22).
- Image builds and the compose smoke test are executed in `integrate` (they need the frontend lockfile).

## Unverified / risks

Backup/restore and rollback drills not performed. RPO/RTO are provisional. CI not executed remotely. Next owner: integrate.

## Development tools used

Local only. No Vercel/GitHub/MCP calls.

CI (`product.yml`) now also runs Ruff, mypy, pytest with `--cov-fail-under=80` and ESLint (added in `quality`).

## Update 2026-12-23 (review: hardening)

nginx: strict CSP (`'self'` only; relaxed policy on `/docs` for Swagger's CDN), Permissions-Policy, `server_tokens off`, security headers repeated in locations that set their own headers (`/assets/` previously lost them), rate limits (sessions 10/min burst 5; uploads/demo 30/min burst 10 per IP → 429). Verified on the rebuilt image: headers present, 7th rapid session request → 429, Edge session through demo/reviews/report with no CSP violations and no third-party requests.
nginx `gzip` enabled (base image default is off): initial transfer 1.27 MB → 0.28–0.42 MB; verified on the rebuilt image.

OpenAI settings passed through Compose; `.dockerignore` added (secrets, `.venv`, `node_modules`, reports excluded from the build context); RUNBOOK "Enabling live AI" section with rollback.
