# Unar build — running handoff (Claude Code ↔ Codex)

Last updated: 2026-12-23 by Claude Code (Opus 5.5). Plan run `f1a8e542aa661ae6`. Resume with `python scripts/factory.py status`; per-task handoffs are in `docs/handoffs/`.

## Status

All 12 tasks are recorded (product, architecture, data, platform, api, ai, design, web, creative, integrate, quality, review). Gate evidence is in `reports/evidence/*.json`.

- **Passed (6):** contracts, isolation, security, recovery, performance, creative-fallback.
- **Blocked (8), each needing an owner decision or human review:** privacy (DPDP/legal), ci (no remote run, push not authorized), market (sign-off), ai-evaluation and cost (live Gemini not approved), accessibility (screen-reader pass), visual (human design review plus missing state screenshots), localization (native Tamil review).
- `project.json` ai: openai / gpt-4o-mini / OpenAI default (owner decision 2026-12-23; plan regenerated). `INITIAL.md` updated to match (OpenAI gpt-4o-mini; plan regenerated again).
- `factory.py verify` / `release-check` → exit 1 by design until those are resolved (`reports/evidence/verify-output.txt`).

## Current task

None. The build is complete; release readiness is blocked only on the human/owner items above.

## Architecture decisions (summary — full list in docs/architecture/overview.md)

- Modular monolith: FastAPI (sync) + DB-backed resumable worker (`python -m app.worker`, or `UNAR_INLINE_WORKER=true` thread) + PostgreSQL 16 + React SPA.
- Anonymous session cookie `unar_session` per demo workspace; all IDs workspace-scoped; foreign → 404.
- AI: LCEL chains with a deterministic **fixture** provider (default, labelled demo) an **OpenAI gpt-4o-mini** adapter (owner choice) and an optional Gemini adapter, gated by `UNAR_LIVE_AI_ENABLED`, the provider key, model and list prices; USD 0.05 ceiling per invocation including retries. Live mode is ON in `backend/.env` (owner request 2026-12-23); tested end to end with gpt-4o-mini.
- pandas computes every number shown; chain 2 prose may not contain digits or unknown review IDs.

## Key commands

```powershell
powershell -ExecutionPolicy Bypass -File infra\dev.ps1 [-DbPort 55433]        # dev: DB in Docker, API :8000, web :5173
docker compose -f infra/docker-compose.yml up --build                       # full stack: web :8080, API :8000
cd backend; .venv\Scripts\python -m pytest tests -q --cov=app --cov-fail-under=80
cd frontend; npm run typecheck; npm run lint; npm test; npm run build; npx playwright test
backend\.venv\Scripts\python tests\product\ai_eval.py
```

## Latest results (2026-12-23)

Backend 78 passed on PostgreSQL 16 (coverage 93.3%), ruff and mypy clean; frontend tsc clean, ESLint 0 errors (1 upstream warning), Vitest 15, build OK; Playwright 18/18 (Edge desktop and mobile, axe WCAG 2.2 AA 0 serious/critical); AI golden set 100%; pip-audit and npm audit clean; compose smoke, worker-kill and backup-restore drills pass; lab LCP 3.4–3.6 s on throttled mobile. Details: `reports/quality/report.md`, `reports/security/report.md`.

## Known issues / limitations

- Live AI never called. OpenAI (added 2026-12-23) and Gemini adapters are gated and cost-capped; see RUNBOOK "Enabling live AI". Fixture results are labelled "Demo · fixture results, not live AI".
- Tamil UI strings are machine-drafted. Edge (Chromium) is the only browser tested. No screen-reader or load test.
- Host port 5432 is used by another local project; use `-DbPort 55433` or `UNAR_DB_PORT`.
- `/docs` is public (fine locally; restrict before a public deploy). Anonymous workspaces only (no accounts).
- Disposable test DB container `unar-test-pg` (port 55432) was started for tests; remove with `docker rm -f unar-test-pg` when done.

## Next recommended action

Owner decisions: approve (or not) live OpenAI (key in `backend/.env`, model, list prices, ceiling) → then rerun `ai_eval.py` live; arrange native Tamil, screen-reader, design and privacy/legal reviews; push to a private repo to run CI. Then record updated evidence and rerun `python scripts/factory.py verify`.
