# Testing and evaluation

Unar's checks fall into five layers. Each proves something different, and none of them makes paid AI calls unless you explicitly ask for a live evaluation.

## A. Automated application tests

### Backend

```bash
cd backend
pip install -r requirements.lock -r requirements-dev.txt
python -m pytest tests -q --cov=app --cov-report=term
python -m ruff check app tests scripts alembic
python -m mypy app --ignore-missing-imports
```

- Tests use a fresh SQLite database per test by default. To run them on PostgreSQL, as CI does, set `UNAR_TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/dbname`.
- The suite forces the demo provider, removes AI key variables and ignores `backend/.env`.

| File | Covers |
|---|---|
| [`test_uploads.py`](../backend/tests/test_uploads.py) | CSV parsing, per-row exclusions, size and row limits |
| [`test_analyses.py`](../backend/tests/test_analyses.py) | Job lifecycle, idempotency, 500-row run, crash recovery, retries, delete, demo mode, live-mode gate |
| [`test_ai_chains.py`](../backend/tests/test_ai_chains.py) | Golden examples, language detection, prompt injection, guardrails, retry policy, insights grounding, provider gating, cost ceiling |
| [`test_reviews.py`](../backend/tests/test_reviews.py) | Filters and search, urgent inbox, resolution, Excel-safe export |
| [`test_dashboard_reports.py`](../backend/tests/test_dashboard_reports.py) | pandas metrics reconciled with stored rows, weekly report numbers and references |
| [`test_isolation.py`](../backend/tests/test_isolation.py) | Workspace isolation (404 for foreign IDs) |
| [`test_data_models.py`](../backend/tests/test_data_models.py), [`test_contract.py`](../backend/tests/test_contract.py) | Migrations versus models, uniqueness and workspace-scoped purge, retention; agreement of the API with `contracts/openapi.json` and the generated client |

Migrations can be checked against PostgreSQL with `python -m alembic upgrade head` followed by `python -m alembic downgrade base`; CI runs both.

### Frontend

```bash
cd frontend
npm ci
npm test            # Vitest + Testing Library
npm run typecheck   # tsc
npm run lint        # ESLint
npm run build       # production build
```

## B. Demo-provider evaluation (offline)

[`tests/product/ai_eval.py`](../tests/product/ai_eval.py) scores the deterministic demo classifier and the guardrails against a hand-labelled synthetic golden set. The set has a tuning subset plus held-out cases in English, Tamil and Tanglish, along with prompt-injection and reply-guardrail cases.

```bash
backend/.venv/bin/python tests/product/ai_eval.py      # Windows: backend\.venv\Scripts\python tests\product\ai_eval.py
```

- It reports field accuracy, high-urgency recall, guardrail block rate and English-summary rate, and writes `reports/quality/ai-evaluation.md` (git-ignored).
- It exits with code 1 if a threshold fails.
- It measures the demo provider only. It says nothing about a live model.

## C. Live AI evaluation (paid, opt-in)

```bash
backend/.venv/bin/python tests/product/ai_eval.py --live
```

This runs the same golden set through the provider configured in `backend/.env`.

- It prints the worst-case cost and asks for confirmation (`--yes` skips the prompt).
- It writes `reports/quality/ai-evaluation-live.md`.
- Run it only with credentials and spending you have approved. Results depend on the model, its version and its settings.
- Live evaluation reports are not committed to this repository.

## D. Human-reviewed multilingual evaluation

**Not yet done.** No bilingual reviewer has assessed the semantic accuracy of live English summaries for Tamil and Tanglish reviews. Until then:

- the automated checks confirm the format: one English sentence, with no Tamil script;
- the evaluations above measure agreement with synthetic labels;
- neither establishes translation quality on real customer data.

## E. Browser end-to-end verification

[`tests/product/e2e/journeys.spec.ts`](../tests/product/e2e/journeys.spec.ts) contains 9 user journeys, each run in a desktop and a mobile viewport:

- the demo run;
- an upload with exclusions;
- a rejected file;
- the review drawer, using only the keyboard;
- the urgent inbox;
- the weekly report;
- export and delete;
- workspace isolation;
- the Tamil toggle.

Every page is checked with axe-core against WCAG 2.2 AA rules.

Requirements:
- Microsoft Edge installed (the config uses the `msedge` channel);
- the backend virtual environment at `backend/.venv`;
- a PostgreSQL database.

```bash
cd frontend
UNAR_E2E_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/unar_e2e npx playwright test
```

Playwright starts its own API on port 8010 (running migrations first) and a Vite server on port 5174, with live AI off.

## Continuous integration

The [product workflow](../.github/workflows/product.yml) runs on every push to `main` and on pull requests. It does not run the browser tests or the AI evaluations, and it never deploys.

- **Backend job** (PostgreSQL 16 service): install from lockfiles, ruff, mypy, migrations up and down, pytest with coverage of at least 80%.
- **Frontend job:** `npm ci`, typecheck, lint, Vitest, build.
- **Compose job:** `docker compose config` validation.
