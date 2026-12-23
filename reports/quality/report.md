# Unar — quality report

- Run `f1a8e542aa661ae6`, task `quality`, role qa (sequential, main session), 2026-12-23, Windows 11, local only.
- Environment: PostgreSQL 16 (disposable container `unar-test-pg`, databases `unar_test` / `unar_e2e`), FastAPI on 127.0.0.1:8010 with the inline worker, Vite on 127.0.0.1:5174, Microsoft Edge 159 (Playwright channel `msedge`). AI provider: **fixture only**; live AI disabled; USD 0 spent.
- Raw outputs: `reports/quality/*.txt`, `reports/quality/e2e-results.json`, screenshots in `reports/quality/screenshots/` (synthetic data only, nothing to redact).

## Results summary

Final rerun after the review hardening (self-hosted fonts, CSP, rate limits): frontend checks and the full Playwright suite passed again (18/18).


| Check | Command | Result |
|---|---|---|
| Backend tests + coverage | `pytest tests -q --cov=app --cov-fail-under=80` (PostgreSQL 16) | **78 passed**, coverage **93.3 %** |
| Backend lint | `ruff check app tests scripts alembic` (`backend/ruff.toml`) | clean |
| Backend types | `mypy app --ignore-missing-imports` | no issues (31 files) |
| Contract | `tests/test_contract.py` (in the suite) | committed OpenAPI == app; every documented endpoint exists; generated client covers every path |
| Frontend types | `tsc -b` | clean |
| Frontend lint | `eslint .` | 0 errors, 1 warning (TanStack Table vs React Compiler, upstream) |
| Frontend unit | `vitest run` | **15 passed** (5 files) |
| Frontend build | `vite build` | OK |
| Browser E2E + axe | `npx playwright test` (desktop 1440×900 and mobile 390×844) | **18 passed**; axe WCAG 2.0/2.1/2.2 A+AA: 0 serious/critical on dashboard, upload, drawer, urgent, report, history, Tamil dashboard; no horizontal scroll on mobile |
| AI fixture evaluation | `tests/product/ai_eval.py` | 100 % field accuracy (32 cases, EN/TA/Tanglish), HIGH recall 100 %, guardrail block 100 % (5/5), English summaries 100 % → `ai-evaluation.md` |
| Containers | `docker compose build` + smoke (integrate) | healthy; demo journey through nginx OK; see `docs/handoffs/integrate.md` |
| Recovery | worker killed mid-job (compose) | resumed, 500/500, no duplicates |

## Acceptance criteria

| AC | Evidence | Verdict |
|---|---|---|
| AC-1 Validate and preview multilingual CSV rows with explicit exclusions | `test_uploads.py` (9: reason codes, row numbers, encoding, size/row limits, BOM, Tamil text); E2E "AC-1": mixed file → "5 of 12 rows", exclusions table with `duplicate_review_id`, preview, start; missing-columns file → clear alert | **Pass** |
| AC-2 Process 200 and 500 rows with recoverable per-row failures and no duplicate results | `test_analyses.py` (13: idempotency, replay, retry of failed rows, lease expiry, cancellation, concurrent claims); 500-row compose run with worker kill → 500/500, unique `review_id`s | **Pass** |
| AC-3 Filter HIGH, resolve and export Excel-safe Tamil CSV with workspace isolation | `test_reviews.py`, `test_isolation.py` (foreign IDs → 404, no session → 401); E2E: urgent inbox only high/open; keyboard drawer resolve with focus kept and returned; export has BOM, quoted header, formula-neutralised cells and Tamil text; second browser session sees no batches | **Pass** |
| AC-4 Reconcile dashboard counts with persisted rows and show unresolved failures | `test_dashboard_reports.py` (reconciled counts, denominators, failed rows excluded from AI charts); E2E dashboard after completion: 200 analysed, charts drill into filtered reviews, table view; failure banner + retry covered by unit/API tests (`failing_provider`) | **Pass** (failure banner not exercised in the browser) |
| AC-5 Verify weekly numbers and review references and generate three actions | `test_dashboard_reports.py` (numbers recomputed by pandas, invented IDs rejected, digits rejected in prose, exactly 3 actions, IST Mon–Sun, insufficient data); E2E: verified-numbers panel separate from prose, 3 actions with review-ID chips | **Pass** |
| AC-6 Validate six fields, English summaries, multilingual fixtures and retry exhaustion | `test_ai_chains.py` (26: schema, delimiter escaping, prompt injection, guardrails, rate-limit/timeout/malformed retries → `needs_review`); golden-set evaluation 100 % | **Pass for the fixture provider; live Gemini not evaluated** |

## Defects found by this pass and fixed

1. Status polling invalidated its own query → progress never finished in the browser (fixed, regression test).
2. Requests could precede the session cookie → 401 on an immediate upload (client awaits the session).
3. Accessibility: text contrast, accessible-name mismatches, legend target size < 24 px, unfocusable scroll regions (fixed; axe now clean).
4. Focus: drawer opener not restored; resolve button removed from the DOM dropped focus; columns remounted rows on URL change; disabling the focused button dropped focus (all fixed).
5. Mobile: History table forced horizontal page scroll (cards below `md`).
6. AI fixture: Tamil "முடி" (hair) matched "முடியவில்லை" (could not) → Tamil app complaints flagged HIGH/food safety (fixed, regression test; demo HIGH 42 → 39).
7. Host port 5432 already in use on this machine → compose/dev ports made configurable.
8. Test harness: running axe inside the open drawer made the focus assertion intermittent (10/10 without it); scan moved after the keyboard flow; the focus check now asserts the exact opener element. The final suite passed 18/18 and the drawer journey 10/10 in repetition.

## Release-gate measurements (2026-12-23)

**Performance (lab)** — production image (nginx), Edge mobile 390×844, 4× CPU slowdown, 1.6 Mbps / 150 ms RTT, cold cache, demo batch of 200 (`lab-performance.json`):

| Route | Before (no gzip, eager routes) | After (gzip + lazy routes) |
|---|---|---|
| /dashboard | LCP 10.0 s, 1278 KB | LCP 3.6 s, FCP 2.3 s, CLS 0, 416 KB |
| /reviews | LCP 7.6 s, 1294 KB | LCP 3.6 s, FCP 2.3 s, CLS 0, 319 KB |
| /reports | LCP 8.5 s, 1261 KB | LCP 3.4 s, FCP 2.0 s, CLS 0, 278 KB |

Fixes: nginx gzip (the base image ships with it off) and route-level code splitting (Recharts ≈ 130 kB gzip now loads only with the dashboard). Budget proposal for field monitoring: LCP ≤ 2.5 s p75 on 4G, INP ≤ 200 ms, CLS ≤ 0.1, initial JS ≤ 220 kB gzip; collect with `web-vitals` once a privacy-reviewed analytics endpoint exists (none today).

**Recovery** — migration round trip `upgrade head → downgrade base → upgrade head` passed (`migration-roundtrip.txt`); `pg_dump -Fc` / `pg_restore` drill restored 20 workspaces, 14 uploads, 2410 rows, 14 analyses, 2410 results, 2 reports with identical counts and `/health/ready` 200 on the restored database (`backup-restore-drill.txt`); worker kill/resume drill and provider-outage behaviour (`live_ai_disabled` 503, batch waits) from integrate.

**Creative fallback** — reduced motion + all web fonts blocked: dashboard and drawer render, 0 running animations, 0 page errors (`lab-performance.json` → `fallback`); no WebGL/GPU features are used; unit tests cover `drawerTransition(reduced)`.

**Live AI (owner-approved, 2026-12-23)**: `gpt-4o-mini` with prompt `2026-12-23.1` and the urgency safety net passed the golden set v2 (32 tuning + 8 held-out cases): field accuracy 98.1%, HIGH recall 14/14, guardrails 5/5, English summaries 100%; held-out 100% (`ai-evaluation-live.md`). Earlier runs: 90.6% / 9 of 11 HIGH, then 96.9% / 12 of 14. Worst-case spend for each run was at most $0.09; the actual charge is on the OpenAI usage page. The fixture provider scores 98.8% but misses one held-out HIGH case (demo mode only).

**Live app test (2026-12-23, OpenAI gpt-4o-mini, isolated database)**: browser upload of `unar-synthetic-20.csv` → 20/20 analysed in 11 s, 0 failed, 7/7 HIGH caught, Live AI badge on dashboard/drawer/report, reply drafts passed the no-refund/no-claimed-action guard, weekly report ready with 3 grounded actions after the `numbers_in_prose` false-positive fix (`screenshots/live-dashboard.png`, `live-drawer.png`, `live-report.png`). Server log contained no review text or keys.

## Not verified / limitations

- **Live AI**: evaluated on 40 synthetic cases only (single run per configuration, no variance estimate, no human review of outputs); the app itself still runs the fixture until the owner switches live mode on in `.env`. Gemini never called.
- Browsers: Edge (Chromium) only; Firefox/Safari not run. Mobile is viewport emulation, not a device.
- Manual screen-reader testing (NVDA/VoiceOver) not performed; axe covers automated rules only.
- Tamil UI strings are machine-drafted and need native-speaker review.
- Performance: no load or field (RUM) data; lab only (below). Dashboard main-thread long tasks ≈ 4 s under 4× CPU slowdown (Recharts render) — watch on low-end phones.
- CI workflow not executed on GitHub (no push authorized).
- Visual regression baselines not stored; screenshots are for human review.
