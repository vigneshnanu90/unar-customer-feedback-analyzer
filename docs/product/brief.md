# Unar (உணர்) — product brief

ஆயிரம் கருத்துகள். ஆழமான புரிதல். · *A thousand opinions. A deeper understanding.*

Source of intent: `INITIAL.md` (reconciled with `project.json`, no conflicts found). Fixture product, synthetic data only.

## Outcome

Managers triage multilingual feedback and read a verified weekly report in five minutes.

## People

| Person | Job to be done | Critical moment |
|---|---|---|
| Restaurant owner / operations manager (buyer and primary user) | Understand 200–500 weekly reviews from Google, Zomato, Swiggy and Amazon | Monday review of last week: what went wrong, what went right, three things to do |
| Customer support staff | Find complaints that need a reply today and draft a polite answer | Morning inbox sweep of HIGH urgency complaints |

Current alternative (observed in brief): reading platform dashboards one by one, copying reviews into spreadsheets, ad-hoc replies. Tamil and Tanglish reviews are often skipped.

## Critical journey (smallest end-to-end slice)

CSV upload → validation and preview → confirm analysis → per-row classification (fixture provider in development) → persisted results → review list and HIGH inbox → dashboard → weekly report → Excel-safe export.

## Journeys, success and failure cases

| ID | Journey | Success | Failure case that must be handled |
|---|---|---|---|
| A1 | Upload a CSV | Valid rows previewed, every exclusion explained with a row number | Missing column, bad date, rating 7, blank text, duplicate ID, empty file → no job can start |
| A2 | Run analysis | 202 + job ID, live progress, counts reconcile (`done + failed + pending = total`) | Worker crash mid-run resumes; 429 / timeout / malformed output retried twice, then `needs_review`; duplicate submit returns the same job |
| A3 | Triage reviews | Combined filters, HIGH inbox, drawer with copyable draft, resolve / reopen | Foreign IDs return 404; resolve never changes urgency; export neutralizes `=cmd` formulas |
| A4 | Read dashboard | Totals, mean rating, sentiment, category, platform, daily trend, urgent counts, all from pandas | Empty and partial batches show labelled denominators and failed rows separately |
| A5 | Weekly report | Monday–Sunday (Asia/Kolkata) week, up to three complaints, top praises, exactly three grounded actions | Empty week → "insufficient data"; invented review IDs or numbers in model prose rejected |
| A6 | AI classification | Six validated fields, English summary, polite draft, no refund promises | Prompt injection in review text is treated as data; retry exhaustion → `needs_review` |

## Decisions

| Decision | Choice | Trade-off / reason |
|---|---|---|
| Identity | Anonymous local session per demo workspace (httpOnly cookie) | No sign-up for the MVP; real identity is an owner decision before real data |
| Tenancy | Workspace owns uploads, analyses, results, reports | All IDs are scoped; foreign IDs are indistinguishable from missing (404) |
| AI provider | Deterministic fixture provider by default; OpenAI `gpt-4o-mini` adapter (OpenAI default region) behind configuration; Gemini adapter kept as an optional alternative | Owner chose OpenAI gpt-4o-mini; spend approved for evaluation runs only; app stays in demo mode until live mode is enabled in `.env`; ceiling USD 0.05 per invocation including retries |
| Metrics | pandas over stored rows only | The model never produces numbers shown to users |
| Retention | 30 days (provisional), purge on delete | Owner must confirm before real data |
| Demo mode | "Try demo" loads a labelled synthetic 200-review dataset | Every fixture result carries a visible "Demo · fixture results" label |

## Exclusions (deferred)

Billing, live sign-in, platform sync / scraping, posting replies, email, push, deployment, PDF export, cross-week trends, same-language replies, external MCP integrations and paid model calls.

## Explicit unknowns (owner decisions before real data or public use)

Identity provider, retention period, OpenAI data terms (retention, training use, data residency), production spending approval beyond evaluation runs, backup / recovery, operations owner, bilingual human evaluation of real model output, translation review of Tamil UI strings.

## Paid components

None in development. The OpenAI adapter (and the optional Gemini adapter) are the only paid components; they run only when live mode is enabled in `.env`, and every invocation is capped at USD 0.05 including retries.

## Acceptance

AC-1 … AC-6 map one-to-one to A1 … A6 in `INITIAL.md` and `PRPs/unar-prp.md`. Golden examples for QA are listed in `INITIAL.md` and encoded as tests in `backend/tests/test_ai_chains.py`.
