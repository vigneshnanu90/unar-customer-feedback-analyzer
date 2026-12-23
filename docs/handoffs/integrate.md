# Task handoff — integrate

- Run `f1a8e542aa661ae6`, task `integrate`, role orchestrator (sequential, main session), 2026-12-23, acceptance: AC-1…AC-6 wired end to end
- Inputs: handoffs of `api`, `platform`, `ai`, `web`, `creative`
- Scope `backend/app/main.py`, `frontend/src/App.tsx`, lockfiles, plus the shared files listed below (written earlier by single owners, recorded here).

## Shared files recorded here

Backend: `app/main.py`, `app/config.py`, `tests/conftest.py`, `tests/test_contract.py` (new), `requirements.txt`, `requirements.lock`, `scripts/export_openapi.py`, `contracts/openapi.json`.
Tooling: `backend/ruff.toml`, `backend/requirements-dev.txt`, `frontend/eslint.config.js`.
Frontend: `src/App.tsx`, `src/main.tsx`, `src/vite-env.d.ts`, `src/index.css`, `src/api/{client,hooks,schema}.ts`, `src/i18n/*`, `src/lib/utils.ts`, `src/test/*`, `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig*.json`, `index.html`, `components.json`, `public/unar-mark.svg`, `playwright.config.ts`.

## Review hardening (2026-12-23)

Fonts self-hosted via `@fontsource-variable/inter` and `@fontsource/noto-sans-tamil` (imported in `src/main.tsx`; Google Fonts links removed from `index.html`) so user IPs never reach a font CDN and the CSP can stay `self`.

Route-level code splitting (`React.lazy` + `Suspense` skeleton in `App.tsx`; `vite.config.ts` pins only core libraries into `vendor`) so Recharts loads only with the dashboard. E2E 18/18 after the change.

OpenAI (2026-12-23): `langchain-openai` added to `requirements.txt`/`requirements.lock` (pip-audit clean); new settings in `app/config.py`, where blank numeric values from a copied `.env.example` now fall back to defaults instead of stopping the app; `error.cost_ceiling` label in EN/TA. Backend 83 passed (94% coverage), frontend checks green; compose smoke with OpenAI selected but unapproved → 503 listing the missing settings, demo still 202.

`backend/tests/conftest.py` now ignores `backend/.env`, forces the fixture provider and drops API keys from the test environment, so a developer's live settings can never make the suite call a paid API. Backend 84 passed.

## Integration defects found and fixed

1. **Progress never finished in the browser.** `useAnalysisStatus` invalidated the `["analysis", id]` prefix, which includes its own key, cancelling and restarting its fetch forever. Fixed (predicate excludes the status query; invalidate only on the active→finished transition). Regression test added; verified the test hangs on the old code.
2. **401 on an immediate first action.** Requests could run before the anonymous session cookie existed. The client now awaits `ensureSession()` for every non-session call and before multipart uploads.
3. **Host port 5432 taken** on this machine by another project → compose ports made overridable (`UNAR_DB_PORT`, `UNAR_API_PORT`, `UNAR_WEB_PORT`; `dev.ps1 -DbPort`). Platform re-recorded.
4. Accessibility and focus defects surfaced by the browser suite — see `docs/handoffs/web.md` (web re-recorded).

## Tests (all local, 2026-12-23)

- Backend `pytest tests -q` → **78 passed** on PostgreSQL 16, coverage 93% (gate 80%) (contract tests: committed OpenAPI == app, every documented endpoint exists, generated client covers every path).
- Frontend `tsc -b` clean · `vitest run` **15 passed** · `vite build` OK.
- `docker compose build` OK (api/worker/migrate 638 MB, web 75 MB). Compose smoke on ports 55433/8001/8081: db/api/web healthy, worker running; `/health/live|ready` ok; SPA deep link 200; `/docs` 200; session cookie httpOnly; demo 200/200 reconciled in the worker container; dashboard mean 2.71; report ready with 3 complaints / 3 actions (mode demo); export `unar-demo-fixture-*.csv` with UTF-8 BOM; no cookie → 401; other workspace → 404; 0 raw review text lines in api/worker logs.
- Recovery drill: worker killed mid-job (80/500), restarted → 500/500, no duplicates.
- Browser E2E (Edge, desktop + mobile): see `quality`.

## Unverified / risks

PostgreSQL run of the full backend suite was done earlier in `api` (73 passed); the 4 contract tests are DB-independent. CI workflow not executed on GitHub (no push authorized). Stack left stopped; volume `unar_unar-db` kept (synthetic data only).

## Development tools used

Local Docker, npm registry, Microsoft Edge. No MCP calls, no paid AI calls.
