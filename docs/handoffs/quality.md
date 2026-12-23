# Task handoff — quality

- Run `f1a8e542aa661ae6`, task `quality`, role qa (sequential, main session), 2026-12-23, acceptance: AC-1…AC-6
- Inputs: `docs/handoffs/integrate.md`, `PRPs/unar-prp.md` acceptance list
- Scope `tests/product/`, `reports/quality/`. Changed: `tests/product/e2e/{helpers.ts,journeys.spec.ts}`, `tests/product/ai_eval.py`, `reports/quality/*`.

## Result

All six acceptance criteria pass for the fixture provider (details and evidence table in `reports/quality/report.md`). Backend 78 passed on PostgreSQL 16 (93 % coverage), ruff/mypy clean, frontend tsc/ESLint/15 vitest/build OK, Playwright 18/18 (Edge desktop + mobile) with axe 0 serious/critical, AI golden set 100 %.

## Defects raised and fixed during the pass

Listed in the report (8 items); fixes landed in their owning tasks, which were re-recorded in order (data, platform, api, ai, web, integrate).

## How to rerun

```powershell
cd backend; $env:UNAR_TEST_DATABASE_URL="postgresql+psycopg://unar:unar@localhost:55432/unar_test"; .venv\Scripts\python -m pytest tests -q --cov=app --cov-fail-under=80
cd ..\frontend; npm run typecheck; npm run lint; npm test; npm run build
npx playwright test     # needs PostgreSQL at UNAR_E2E_DATABASE_URL (default localhost:55432/unar_e2e) and Edge
cd ..; backend\.venv\Scripts\python tests\product\ai_eval.py
```

## Unverified / risks

Human review of live OpenAI outputs, non-Chromium browsers, screen readers, native Tamil review, load testing and remote CI are not verified (see report). Next owner: review.

## Development tools used

Local only: Docker (PostgreSQL), Microsoft Edge via Playwright, npm/PyPI for dev tooling. No MCP calls, no paid AI.

## Update 2026-12-23 (OpenAI)

`tests/product/ai_eval.py --live` runs the same golden set through the configured live provider after printing the worst-case cost and asking for confirmation (writes `reports/quality/ai-evaluation-live.md`). Not run: live AI is not approved. Playwright was not rerun for this change (backend provider plus one i18n label; vitest string-parity covers the label).
