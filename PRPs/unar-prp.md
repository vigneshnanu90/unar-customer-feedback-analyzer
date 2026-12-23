# Implementation plan for unar

Managers triage multilingual feedback and read a verified weekly report in five minutes.

## Scope and decisions

# Unar (உணர்) | Customer feedback analyzer

ஆயிரம் கருத்துகள். ஆழமான புரிதல்.

Build the Social Eagle ReviewLens use case (pages 3–5) under the name Unar. Help an Indian restaurant manager understand 200–500 weekly reviews in five minutes and support staff find the complaints that need a reply today. React replaces the reference Streamlit interface. Preserve both LangChain workflows.

## Local MVP and ownership

Use FastAPI, SQLAlchemy, Alembic, PostgreSQL and a resumable Python worker. React, strict TypeScript, Vite, Tailwind, shadcn/ui, Recharts and TanStack Query/Table. Document Windows setup and Docker Compose. Start with a local session per demo workspace, no sign-up. Only members may access their workspace. Test two independent sessions A and B. Reject missing sessions and hide foreign IDs across files, reads, jobs, writes and exports. Recheck permission on retries. Purge batches and derived data on deletion or after 30 days (provisional). Do not log raw reviews or secrets.

Use synthetic data only during development. No external MCP integrations, posting replies, email, push or deployment. Paid AI calls only for owner-approved evaluation runs within the cost ceiling. Defer billing, live sign-in, platform sync, PDF, trends across weeks and same-language replies. Owner decisions so far: AI provider OpenAI, model gpt-4o-mini, region OpenAI default. Before real data or public use the owner must still decide identity, retention, provider data terms, production spending, recovery and operations.

## Contracts and acceptance

Version routes under /api/v1. Publish OpenAPI and a typed client. Validate inputs, return typed errors with row numbers where applicable. Scope all identifiers to the workspace. Use idempotency keys on job creation. For each module test success, cross-workspace denial and recovery. Backend owns data and APIs, AI owns chains, frontend owns screens, QA verifies A1–A6.

- A1 uploads. POST /uploads accepts UTF-8 CSV with review_id,date,platform,rating,review_text. Support quoted commas, newlines, BOM and Tamil. Validate ISO dates, ratings 1–5, missing columns, blanks and duplicate IDs within the upload. Preview valid rows and explain exclusions before confirmation. Do not start empty jobs. Provide synthetic 20, 200, 500 and malformed fixtures with Google, Zomato, Swiggy and Amazon.
- A2 analysis. POST /analyses from a validated upload returns 202 and job ID. GET /analyses/{id}/status exposes queued, running, completed, partial or failed and reconciled counts. Worker claims rows transactionally, persists per-row progress and resumes unfinished rows after interruption. Unique result per batch and review ID. POST /analyses/{id}/retry reprocesses failed rows only. Test refresh, crash, duplicate submission, 429, timeout and malformed output.
- A3 reviews. GET /analyses/{id}/reviews supports search, pagination and combined date, platform, language, rating, category, urgency, status and sentiment filters. HIGH inbox displays high only. GET /reviews/{id} shows source, summary and copyable draft. PATCH /reviews/{id} marks resolved or reopens without changing urgency. GET /analyses/{id}/export returns Excel-safe UTF-8 BOM CSV with source, six fields and status, preserving Tamil and neutralizing formula injection.
- A4 dashboard. GET /analyses/{id}/dashboard returns totals, mean rating, sentiment, category, platform, daily trends and urgent counts. Pandas computes all metrics. Show failed rows separately and label denominators. Test empty, partial and complete batches. Chart selections open filtered reviews.
- A5 reports. GET /analyses/{id}/report for a selected week (Monday–Sunday India time). Chain two groups compact summaries with source IDs, chunking as needed. Rank up to three complaints and top praises using deduplicated supporting IDs. Require exactly three grounded actions when evidence permits. Show insufficient data for empty input. Reject invented IDs or times. Calculate all counts and percentages from stored rows in pandas. Render verified values separately from prose. Test every number against the table. GET /analyses lists history with resume, view and export. DELETE /analyses/{id} cancels pending work and purges results.
- A6 AI. Chain one uses LangChain ChatPromptTemplate, LCEL, with_structured_output and Pydantic. Preserve review_id outside model output. Require sentiment (positive/neutral/negative), category (food_quality/delivery/price/staff/packaging/app), urgency (low/medium/high), language (English/Tamil/Tanglish), one English sentence in summary and polite suggested_reply. Human reviews drafts. Never promise refunds or claim completed action. Treat review content as untrusted data. No tools. Batch 20, max concurrency 5 initially, timeout 30 seconds per attempt, two bounded retries with backoff then needs_review. Checkpoint valid rows independently.

Use deterministic labelled demo fixtures behind the same provider interface. Make demo mode explicit. Never present fixture results as live model output. Implement a configurable OpenAI adapter (langchain-openai, model gpt-4o-mini, OpenAI default region) with the key only in the backend-only ignored .env; keep a Google Gemini adapter as an optional alternative behind the same interface. Live usage in the app stays off until the owner enables it in .env. Enforce a ceiling of USD 0.05 per chain invocation including retries, checked before any request is sent. Spend is authorized only for owner-approved evaluation runs on synthetic data. Test both chains offline including prompt injection. Separately record pending bilingual human evaluation of real model outputs.

Golden examples for QA
- "Wrong order delivered" → negative, delivery, high.
- "சாப்பாடு மிகவும் சுவையாக இருந்தது" → positive, food_quality, low, customer enjoyed the food.
- "Bill la extra charge pottanga" → negative, price, customer reported an extra charge.
- "Chicken saapta apram vomiting aachu" → high, reported illness without asserting causation. Abuse, refund escalation and wrong orders also need same-day attention.

## Interface

Choose a calm, compact operations dashboard for daily triage. Reserve an editorial layout for the weekly report. Use an indigo accent, slate text, white surfaces and accessible status labels. Inter and Noto Sans Tamil with system fallbacks. Show Unar and உணர் together. English and Tamil UI strings, English report summaries. Offer Try demo and Upload CSV on entry. Prioritize the working workflow over a marketing page.

Routes /dashboard, /upload, /reviews, /urgent, /reports, /history. Collapsible sidebar, mobile cards, keyboard-accessible review drawer, visible focus, chart text alternatives. Use subtle Motion transitions with instant reduced-motion fallback. No 3D. Test long Tamil, mobile and desktop, empty, loading, denied, failed, retry, progress and success states. Record screenshots and test evidence. Owner reviews usability and translations.

## Resolved project

~~~json
{
  "schema_version": 1,
  "slug": "unar",
  "profile": "fastapi-react-postgres",
  "outcome": "Managers triage multilingual feedback and read a verified weekly report in five minutes.",
  "modules": [
    "uploads",
    "analysis",
    "reviews",
    "dashboard",
    "reports"
  ],
  "tenancy": "workspace",
  "auth": "session",
  "markets": [
    "IN"
  ],
  "locales": [
    "en",
    "ta"
  ],
  "data_class": "internal",
  "retention_days": 30,
  "hosting": "local",
  "billing": "none",
  "payments": "none",
  "ai": {
    "workflow": "structured",
    "provider": "openai",
    "model": "gpt-4o-mini",
    "region": "OpenAI default",
    "retrieval": "none",
    "tools": [],
    "approval": false,
    "max_steps": 3,
    "max_cost_usd": 0.05
  },
  "design": {
    "direction": "Calm indigo analytics dashboard with bilingual typography and urgent review triage",
    "ui": "tailwind-shadcn",
    "motion": "motion",
    "scene": "none",
    "surface": "none",
    "fallback": "none",
    "reduced_motion": "static"
  },
  "acceptance": [
    "A1 Validate and preview multilingual CSV rows with explicit exclusions.",
    "A2 Process 200 and 500 rows with recoverable per-row failures and no duplicate results.",
    "A3 Filter HIGH, resolve and export Excel-safe Tamil CSV with workspace isolation.",
    "A4 Reconcile dashboard counts with persisted rows and show unresolved failures.",
    "A5 Verify weekly numbers and review references and generate three actions.",
    "A6 Validate six fields, English summaries, multilingual fixtures and retry exhaustion."
  ],
  "mcp_servers": []
}
~~~

## Build graph

Use the selected stack (candidate) — FastAPI, SQLAlchemy + Alembic, React + TypeScript + Vite, PostgreSQL

MCP candidates require a live tool check and the [approval policy](../rules/mcp.md).
See tasks.json for each intent, exact tool, control and fallback.

| Task | Owner | Requires | MCP candidates |
|---|---|---|---|
| product | [product](../agents/product-agent.md) | Ready | Local only |
| architecture | [architect](../agents/architect-agent.md) | product | Local only |
| data | [database](../agents/database-agent.md) | architecture | Local only |
| platform | [platform](../agents/platform-agent.md) | architecture | Local only |
| api | [backend](../agents/backend-agent.md) | data | Local only |
| ai | [ai](../agents/ai-agent.md) | data | Local only |
| design | [design](../agents/design-agent.md) | product | Local only |
| web | [frontend](../agents/frontend-agent.md) | design, architecture | Local only |
| creative | [motion](../agents/motion-agent.md) | design, architecture | Local only |
| integrate | [orchestrator](../agents/ORCHESTRATOR.md) | api, platform, ai, web, creative | Local only |
| quality | [qa](../agents/qa-agent.md) | integrate | Local only |
| review | [security](../agents/security-agent.md) | integrate | Local only |

## Acceptance

- [ ] AC-1 — A1 Validate and preview multilingual CSV rows with explicit exclusions.
- [ ] AC-2 — A2 Process 200 and 500 rows with recoverable per-row failures and no duplicate results.
- [ ] AC-3 — A3 Filter HIGH, resolve and export Excel-safe Tamil CSV with workspace isolation.
- [ ] AC-4 — A4 Reconcile dashboard counts with persisted rows and show unresolved failures.
- [ ] AC-5 — A5 Verify weekly numbers and review references and generate three actions.
- [ ] AC-6 — A6 Validate six fields, English summaries, multilingual fixtures and retry exhaustion.

## Required evidence

contracts, isolation, security, privacy, recovery, ci, market, ai-evaluation, cost, accessibility, performance, visual, creative-fallback, localization

Follow the [contract template](../templates/contracts.md) and [release policy](../rules/release.md). The task JSON contains scopes and skills.

Review [the generated contract checklist](unar/contracts.md).
