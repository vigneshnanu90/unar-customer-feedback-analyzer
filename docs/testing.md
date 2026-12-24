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
- Concurrency tests (claim races, 4 workers over 500 rows, concurrent finalizers, retries, duplicate submissions and report requests) are marked `postgres` and skipped on SQLite, which cannot run them faithfully.
- The suite forces the demo provider, removes AI key variables and ignores `backend/.env`.

| File | Covers |
|---|---|
| [`test_uploads.py`](../backend/tests/test_uploads.py) | CSV parsing, per-row exclusions, size and row limits |
| [`test_analyses.py`](../backend/tests/test_analyses.py) | Job lifecycle, idempotency, 500-row run, crash recovery, retries, delete, demo mode, live-mode gate |
| [`test_ai_chains.py`](../backend/tests/test_ai_chains.py) | Golden examples, language detection, prompt injection, guardrails, retry policy, insights grounding, provider gating, cost ceiling |
| [`test_reviews.py`](../backend/tests/test_reviews.py) | Filters and search, urgent inbox, resolution, Excel-safe export |
| [`test_dashboard_reports.py`](../backend/tests/test_dashboard_reports.py) | pandas metrics reconciled with stored rows, weekly report numbers and references |
| [`test_isolation.py`](../backend/tests/test_isolation.py) | Workspace isolation (404 for foreign IDs) |
| [`test_signals.py`](../backend/tests/test_signals.py) | HIGH-urgency policy signals in three languages, look-alikes that must not raise urgency, escalation topic, summaries, negation, Tanglish detection |
| [`test_eval_integrity.py`](../backend/tests/test_eval_integrity.py) | Challenge set frozen by checksum and balanced; no shared text between evaluation sets, samples and the demonstration CSV; no evaluation review copied into the classifier |
| [`test_ask.py`](../backend/tests/test_ask.py) | Ask Unar intents, verified figures, digit-free wording, read-only; calendar weeks counted from today (India time) with labelled fallback; platform and topic filters kept in week comparisons |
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

[`tests/product/ai_eval.py`](../tests/product/ai_eval.py) runs the application's own classification pipeline over three sets:
- a 304-review synthetic multilingual benchmark (English, Tamil and Tanglish; dev and held-out splits; provisional labels);
- a 60-case challenge set, frozen before the PR #5 rule changes and reported separately;
- the 40-case legacy regression set.

It scores each metric separately and per language, and checks the guardrails against unsafe model outputs. The dataset, label policy, metrics and current baseline are in [docs/ai-evaluation.md](ai-evaluation.md).

```bash
backend/.venv/bin/python tests/product/ai_eval.py      # Windows: backend\.venv\Scripts\python tests\product\ai_eval.py
```

- It writes `reports/quality/ai-evaluation.md`, `ai-evaluation.json` and a reviewer sheet `human-review.csv` (all git-ignored).
- It exits with code 1 if a hard gate fails (guardrail block rate below 100%) or a fixture metric falls below [`fixture-baseline.json`](../tests/product/eval/fixture-baseline.json).
- It measures the demo provider only. It says nothing about a live model.
- The hard guardrail gate holds 18 unsafe outputs. Since PR #8, ten of them are judged against the review they
  answer, for example a refund acknowledged while the review says it is still pending.
- `--dataset semantics` runs the Tamil and Tanglish meaning set (33 cases) on its own. It was held out in PR #8
  and has been a regression benchmark since PR #9.
- `--dataset multilingual-challenge` runs the 48-case PR #9 challenge set on its own.
- Every subset report adds deterministic semantic checks of each summary against its review, reported beside the
  gate, not in it. It also shows how each result was produced and the model's own answers against the final ones.
- `--cases ID,ID,...` keeps only the named cases of a dataset. Use it for a re-check named before the run, never
  for cases chosen from a run's results. The report says it describes only those cases.

## C. Live AI evaluation (paid, opt-in)

```bash
backend/.venv/bin/python tests/product/ai_eval.py --live --dry-run --dataset smoke   # free: plan, sends nothing
backend/.venv/bin/python tests/product/live_workflow.py --api http://127.0.0.1:PORT \
    --approved-model openai:gpt-4o-mini --max-usd 1.00                               # PAID: application workflow
```

- **The dry run** stops before the first request. It builds every real prompt to price it and reports missing
  settings by name, without printing any key. It writes `reports/quality/ai-evaluation-live-dry-run.md` and creates
  no provider client.
- **A paid run** must name its dataset, the approved provider and model, and the approved spend. It refuses before any
  request if the configuration differs or the worst case is higher. It is judged by the eight-part gate and writes
  a new folder under `reports/quality/live/` (git-ignored), never overwriting an earlier run.
- **Approval:** run it only with credentials and spending you have approved. Results depend on the model, its
  version and its settings.

- **Worker log:** pass `--worker-log PATH` to `live_workflow.py` so the report can separate the model's own labels
  from deterministic corrections and list rejected attempts. The worker logs review IDs, labels and reason codes,
  never review text.
- **Human review sheets** from several runs combine into one, highest priority first:
  `python tests/product/ai_eval.py --combine-human-review OUT.csv RUN_FOLDER ...`.

What has been run, and the full procedure, is in [live-ai-verification.md](live-ai-verification.md).

## D. Human-reviewed multilingual evaluation

**Not yet done** (status `NOT_RUN`). Each live run writes `human-review-sheet.csv` for it; the procedure and scoring
criteria are in [human-review.md](human-review.md). No bilingual reviewer has assessed the semantic accuracy of live English summaries for Tamil and Tanglish reviews. Until then:

- the automated checks confirm the format: one English sentence, with no Tamil script;
- the evaluations above measure agreement with synthetic labels;
- neither establishes translation quality on real customer data.

## E. Browser end-to-end verification

[`tests/product/e2e/journeys.spec.ts`](../tests/product/e2e/journeys.spec.ts) contains 11 user journeys, each run in a desktop and a mobile viewport:

- the demo run;
- an upload with exclusions;
- a rejected file;
- the review drawer, using only the keyboard;
- the urgent inbox;
- the weekly report;
- export and delete;
- workspace isolation;
- the Tamil toggle;
- drawer focus after the opened review leaves the list (resolved in the urgent inbox);
- the asynchronous weekly report, from queued to ready without a refresh.

[`intelligence.spec.ts`](../tests/product/e2e/intelligence.spec.ts) adds 9 customer-intelligence journeys on the two-week demo scenarios, also on desktop and mobile:

- week-over-week comparison with cited AI wording, and custom weeks in the URL;
- drill-down from a comparison into the week's reviews across batches, with removable filter chips;
- the dashboard compare toggle;
- Tamil, Tanglish and English suggested replies, an edit that is kept, and no publish action;
- aspects with quoted evidence, and drill-down from the dashboard aspects card;
- the PDF download (filename, headers, PDF signature);
- Ask Unar, including a refused prompt-injection question and a drill-down link without the search text;
- weekly email settings with email disabled on the server, and the sandboxed preview;
- the grouped navigation.

It also sweeps the new pages (Compare weeks, Ask Unar, Settings, the dashboard comparison and a drill-down) at the five widths below, and Compare weeks, Ask Unar and Settings in Tamil at 360 px.

[`responsive.spec.ts`](../tests/product/e2e/responsive.spec.ts) opens every main page at 360, 390, 768, 1024 and 1440 px wide, and the Tamil interface at 360 px. Each page must not scroll horizontally and must have one `h1`.

Every page is checked with axe-core against WCAG 2.2 AA rules, including target size.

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

The [product workflow](../.github/workflows/product.yml) runs on every push to `main` and on pull requests. It does not run the browser tests or the live AI evaluation, and it never deploys.

- **Backend job** (PostgreSQL 16 service): install from lockfiles, ruff, mypy, migrations up and down, pytest with coverage of at least 80%, the offline AI evaluation (hard gates plus the fixture regression baseline), and a check that `contracts/openapi.json` matches the app.
- **Frontend job:** `npm ci`, a check that the generated `src/api/schema.ts` matches the contract, typecheck, lint, Vitest, build.
- **Compose job:** `docker compose config` validation.
