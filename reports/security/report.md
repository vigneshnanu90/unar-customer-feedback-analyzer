# Unar — security and privacy review

- Run `f1a8e542aa661ae6`, task `review`, role security (sequential, main session), 2026-12-23. Local review of source, configuration and test evidence; no penetration test by a third party. **This is not a certification.**
- Scope: `backend/app`, `frontend/src`, `infra/`, `.github/workflows/product.yml`, `samples/`. Evidence: `reports/quality/*`, `docs/handoffs/integrate.md` (compose smoke + recovery drill), audits in this folder.

## Assets, actors and trust boundaries

| Asset | Class | Where |
|---|---|---|
| Uploaded review text, ratings, dates, platform | Customer content (may contain names/phones written by reviewers) | PostgreSQL `upload_rows`, `review_results` |
| AI labels, summaries, reply drafts, weekly reports | Derived content | PostgreSQL |
| Session token | Credential | Browser cookie only; DB stores SHA-256 |
| `OPENAI_API_KEY` / `GOOGLE_API_KEY` (future) | Secret | Backend `.env` or `infra/.env` only (git-ignored, excluded from the Docker build context by `.dockerignore`), never sent to the browser or logged |

Actors: anonymous workspace owner (browser), worker process, AI provider (fixture today; OpenAI or Gemini when approved). Boundaries: browser → nginx → API (same origin); API/worker → PostgreSQL; worker → AI provider (only review text + rating, delimited, no identifiers or workspace data).

## Controls verified

| Control | Implementation | Evidence |
|---|---|---|
| Object authorization | Every query filters by `workspace_id` from the session; foreign IDs return 404, no cookie returns 401 | `test_isolation.py`; E2E second browser context; compose smoke |
| Session | 256-bit `secrets.token_urlsafe`, stored hashed, expiry 30 d (`UNAR_SESSION_DAYS`), cookie `HttpOnly; SameSite=Lax; Secure` (configurable for local http) | `auth/__init__.py`; compose smoke header check |
| CSRF | SameSite=Lax (no cross-site POST/PATCH/DELETE cookies), CORS restricted to one origin, JSON/multipart API only | `main.py` CORS config |
| Browser hardening | CSP `default-src 'self'` (no third-party script/font/connect), `frame-ancestors 'none'`, nosniff, Referrer-Policy, Permissions-Policy, `server_tokens off`; fonts self-hosted | rebuilt image header check; Edge run: 0 CSP violations, 0 third-party requests |
| Abuse limits | nginx 10 sessions/min and 30 uploads-demo/min per IP (429); upload ≤ 2 MiB / 2000 rows; nginx body ≤ 3 MiB | burst test: 7th session → 429; `test_uploads.py` limits |
| CSV injection | Export prefixes `= + - @ TAB CR` cells with `'`; UTF-8 BOM; quoted | `test_reviews.py`; E2E export check |
| Input validation | UTF-8 only, required columns, rating 1–5, ISO dates, duplicates, length caps; invalid rows excluded with reasons | `test_uploads.py`, samples `invalid-*` |
| Prompt injection | Review text delimited and escaped as data; system prompt forbids following embedded instructions; Pydantic schema; guardrails reject refund/compensation promises, claimed actions, non-English or multi-sentence summaries; report prose may not contain digits or unknown review IDs; numbers come from pandas | `test_ai_chains.py`; golden set 5/5 unsafe outputs rejected; injection sample still HIGH/negative |
| Model authority | Model output never changes authorization, status or workspace; replies are drafts with "Human review required"; no posting/email integration exists | code review; UI copy |
| Live-AI gate and cost ceiling | OpenAI or Gemini runs only with `UNAR_LIVE_AI_ENABLED=true` + key + model (+ region for Gemini) + positive list prices + positive ceiling; otherwise 503 `live_ai_disabled` naming the missing settings. Each call is priced worst-case before sending and refused above `UNAR_AI_MAX_COST_USD` (`cost_ceiling`, not retried); SDK retries off | `test_ai_chains.py` gate, offline-provider and cost-guard tests (fake key aimed at a closed local port); compose smoke with `UNAR_AI_PROVIDER=openai` → 503 listing missing settings |
| Logging | Access log has method, route template, status, duration, request ID; no bodies, review text, filenames or cookies | compose drill: 0 raw review strings in api/worker logs |
| Retention and deletion | User delete removes results, reports, upload rows and upload; worker purges data older than `UNAR_RETENTION_DAYS` (30) | `test_data_models.py` (scoped purge, retention of old batches and expired sessions), `test_analyses.py` (delete during processing); E2E delete |
| Secrets | None in repo (pattern scan clean); `.env*` git-ignored except `.env.example`; planner refuses to record `.env*` | scan; `.gitignore` |
| Containers | Non-root nginx image; API image runs as non-root user; DB/API/web ports bound to 127.0.0.1 in compose | Dockerfiles, compose |
| Dependencies | `pip-audit` on `requirements.lock`: no known vulnerabilities; `npm audit`: 0 | `pip-audit.txt`, `npm-audit.txt` |

## Findings

| ID | Severity | Finding | Status / mitigation | Owner |
|---|---|---|---|---|
| S-1 | Medium (fixed) | No rate limits: anonymous clients could create unlimited workspaces and demo batches (storage growth) | nginx limits added; retested (429). App-level limit is still needed if the API is exposed without nginx | platform |
| S-2 | Low (fixed) | Third-party Google Fonts requests leaked user IPs and blocked a strict CSP | Fonts bundled; CSP `self` | web |
| S-3 | Low (fixed) | Security headers lost on `/assets/` (nginx `add_header` inheritance) | Repeated per location; retested | platform |
| S-4 | Low (fixed) | Tamil keyword collision mislabelled app complaints as food-safety HIGH (integrity of triage) | Fixed with regression test | ai |
| S-5 | Low (open) | `/docs` and `/openapi.json` are public | Acceptable for a demo; disable (`docs_url=None`) or protect before a public deployment | platform |
| S-6 | Low (open) | Anonymous workspaces: losing the cookie loses access; anyone with the cookie has full access; no account recovery or MFA | By design for the MVP; real accounts needed before paying customers | product |
| S-7 | Info (open) | Uploaded reviews can contain reviewer names/phone numbers; they are stored in plain text (DB-level encryption at rest depends on hosting) | Disclose in privacy notice; enable volume encryption in hosting; 30-day retention default | product/platform |
| S-8 | Info (open) | HSTS not set (only meaningful behind TLS) | Add at the TLS terminator when deployed | platform |
| S-10 | Medium (fixed) | The cost ceiling was only checked for being positive and never applied to a request | Per-call worst-case guard added before any paid provider can run; tests added | ai |
| S-11 | Low (fixed) | No `.dockerignore`: local `.env`, `.venv` and Windows `node_modules` entered the build context (the frontend build copied all of `frontend/`) | `.dockerignore` excludes secrets and local artefacts; images rebuilt; no `.env` in the api image | platform |
| S-9 | Info (open) | `style-src 'unsafe-inline'` required by chart/motion inline styles | Low risk (no inline script allowed) | web |

No critical or high findings open.

## Requires qualified review before production

- **Privacy law (India DPDP Act 2023)**: lawful basis for processing reviewer personal data scraped/exported from platforms, notice, retention and data-principal requests; platform terms of service for exporting reviews (Google, Zomato, Swiggy, Amazon).
- **Live OpenAI/Gemini**: data-processing terms, data residency, whether prompts are retained or used for training, the model and spend must be approved by the owner; set a monthly budget in the provider console too; then rerun the golden set against the live model.
- Third-party penetration test and a manual screen-reader pass are not performed.

## Development tools

Local only: source review, Docker, curl, Microsoft Edge (Playwright), `npm audit`, `pip-audit` (queries public vulnerability databases with package names/versions only). No MCP tools, no paid AI calls, nothing published.
