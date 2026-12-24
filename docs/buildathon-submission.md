# Buildathon submission: Unar (உணர்)

A one-page summary for judges. Each item links to the evidence. All figures come from the runs and tests
described in the linked documents. No customer testimonials, adoption figures or business outcomes exist, and
none are claimed.

## 1. Project

**Unar (உணர், "to sense")**, an AI customer-feedback analyzer for Indian restaurants. Repository:
https://github.com/vigneshnanu90/unar-customer-feedback-analyzer

## 2. Use case and track

The **ReviewLens: Customer Feedback Analyzer** use case of the Social Eagle AI Academy intermediate track (Track 1:
Gen AI | LangChain; core skill: structured LLM output). See [README](../README.md#social-eagle-buildathon).

## 3. Problem

Restaurants receive hundreds of reviews on Google, Zomato, Swiggy and Amazon, in English, Tamil and Tanglish
(romanised Tamil). The complaints that need a reply today, such as a foreign object, an allergy ignored or a refund
still pending, are buried among praise and minor remarks. Their meaning often turns on a single Tamil word.

## 4. What Unar does

- Upload a CSV. Every review is classified for sentiment, category, urgency and language, with a one-sentence
  English summary and a suggested reply.
- An urgent inbox lists HIGH complaints.
- Reply drafts in the customer's language.
- A weekly report and PDF whose numbers are computed from the data, not by the model.
- Week-over-week comparison and Ask Unar (questions answered from verified figures).
- An optional weekly email.

## 5. Languages

English, Tamil (script) and Tanglish, including text that mixes Tamil script with Latin letters. The interface is in
English and Tamil. See [README](../README.md#supported-languages).

## 6. Architecture

React, TypeScript and Vite on the front end; FastAPI, SQLAlchemy, Alembic and PostgreSQL behind it; a
database-backed worker for batches. The reference Streamlit app was replaced on purpose, for persistent history,
restart-safe batches and typed API contracts. See [architecture](architecture/overview.md) and
[README](../README.md#architecture).

## 7. AI design

- LangChain LCEL chains with Pydantic structured output (`with_structured_output()`).
- Batched classification with bounded concurrency; map-then-reduce weekly insights.
- The model is OpenAI `gpt-4o-mini` when live AI is enabled. The default is a deterministic offline demo analyser,
  which is always labelled as such.

## 8. Safety and guardrails

- **Enum-checked outputs**, plus English single-sentence summaries.
- **Replies:** a reply-claim policy blocks promises, compensation, timelines and completed-action claims. It allows
  an acknowledgement only of what the customer confirmed.
- **Summaries:** a summary that contradicts its review is rejected and retried, never stored. Examples:
  - a denied or past foreign object reported as found;
  - undercooked food called missing or spoiled;
  - a refund's status reversed.
- **Urgency:** a multilingual HIGH safety net can raise urgency but never lower it.
- **Bounded retries.** A review that keeps failing is marked "needs review", never filled with invented output.

See [multilingual replies](multilingual-replies.md) and
[live AI verification](live-ai-verification.md#final-multilingual-verification-pr-9-24-december-2026).

## 9. Numbers you can trust

Every count, percentage and mean in reports, comparisons and answers is computed with pandas over stored rows. The
model writes only themes and actions that cite review IDs. Prose with invented numbers or unknown IDs is rejected.
See [README](../README.md#buildathon-requirements-and-verification), requirement 4.

## 10. Completion criteria

All six criteria and the three stretch goals are implemented. Each has automated tests, with the caveats listed in
the [requirements table](../README.md#buildathon-requirements-and-verification). Criterion 3, the semantic accuracy
of Tamil and Tanglish summaries, is only partly established until human review is done.

## 11. Live AI verification

All live runs used `openai:gpt-4o-mini` on synthetic reviews only. PR #9 ran from revision `f3d91fb`, prompt
`2026-12-24.4`:

- **Smoke set through the application (30 reviews):**
  - 30 of 30 usable;
  - sentiment, category and language 100%; urgency 96.7%;
  - HIGH recall and precision 11/11;
  - no accepted unsupported claim;
  - every open HIGH complaint is in the weekly report;
  - gate WARNING (passes).
- **Harder meaning sets (33 and 48 cases):** both fail the smoke thresholds. The failures are documented case by
  case.
- **Fixes after the runs:** checked by offline replay and one predeclared live re-check.

See [live AI verification](live-ai-verification.md).

## 12. Evaluation datasets

| Dataset | Cases | Role |
|---|---|---|
| Multilingual benchmark | 304 | Offline demo analyser; dev and held-out split |
| Challenge (v1) | 60 | Offline; frozen before the PR #5 rule changes |
| Live smoke | 30 | Live; frozen since PR #6 |
| Semantics | 33 | Live; a regression benchmark since PR #9 |
| Multilingual challenge (v1) | 48 | Live; frozen before its first run in PR #9 |

Every case is synthetic. Labels are provisional. See [AI evaluation](ai-evaluation.md).

## 13. Human review

**NOT_RUN.** A prioritised bilingual review sheet and a scoring guide are ready ([human review](human-review.md)).
No independent reviewer has scored any row, and no human-review result is claimed.

## 14. Cost control

- Every paid run is planned first with a dry run that sends nothing.
- Each run reserves its worst case against a ceiling (`UNAR_AI_MAX_RUN_COST_USD`, default $1.00) and refuses calls
  beyond it.
- PR #9's live work stayed within a $1.00 budget; the ledger is in
  [live AI verification](live-ai-verification.md#final-multilingual-verification-pr-9-24-december-2026).

## 15. Privacy and secrets

- Only synthetic reviews are used.
- Keys are loaded from `.env` as secrets and are never committed, logged or shown. Logs record review IDs, labels and
  reason codes, never review text.
- Live evidence folders are git-ignored because they hold raw model output.

## 16. How to run

`docker compose -f infra/docker-compose.yml up --build -d`, then open http://localhost:8080. See the
[README quick start](../README.md#quick-start) and [setup](setup.md).

## 17. Demo

A 16-step, 3–5 minute script with a pre-demo checklist and an offline fallback: [demo guide](demo-guide.md).

## 18. Testing

- **Backend:** pytest (SQLite and PostgreSQL), ruff and mypy, coverage above 95%.
- **Frontend:** lint, typecheck, Vitest and build.
- **Browser:** Playwright journeys on desktop and mobile.
- **Offline AI evaluation gate:** `python tests/product/ai_eval.py`.

See [testing](testing.md).

## 19. Known limitations

- Live quality has been measured only on synthetic reviews written by one author, not on real customer text.
- Labels are provisional, and human review has not been run.
- The summary and claim checks read the objects, food states and refund wording they list. A paraphrase outside
  that vocabulary can pass them.
- On the harder meaning sets, the live model's urgency (79–83%) and category (about 88%) accuracy fall short of the
  smoke thresholds.
- Real SMTP delivery, opening the export in Microsoft Excel, and live throughput for 200+ rows have not been
  verified.

See [README known limitations](../README.md#known-limitations).
