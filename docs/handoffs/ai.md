# Task handoff — ai

- Run `f1a8e542aa661ae6`, task `ai`, role ai (sequential, main session), 2026-12-22, acceptance AC-5 (chain 2 grounding), AC-6
- Inputs: `docs/handoffs/data.md`, `docs/architecture/overview.md#ai-workflows`, `INITIAL.md` A5/A6 and golden examples
- Scope `backend/app/ai/`. Changed: `schemas.py`, `prompts.py`, `guards.py`, `fixture.py`, `providers.py`, `runtime.py`, `classify.py`, `insights.py`, `__init__.py`; tests `backend/tests/test_ai_chains.py` (agreed extra path).

## Implementation

- **Chain 1** `build_classify_chain`: `ChatPromptTemplate` → provider structured model (`llm.with_structured_output(ReviewAnalysis)` for Gemini, deterministic `RunnableLambda` for the fixture) → Pydantic coercion → guardrails. `review_id` is never rendered into the prompt nor present in the output schema; the worker re-attaches it. Review text is wrapped in `<review>` delimiters and break-out tags are escaped.
- **Bounds** (`runtime.py`, `classify_batch`): batch ≤ 20 (worker), `RunnableLambda.batch(..., max_concurrency=5)`, 30 s per-attempt timeout, initial attempt + 2 retries with exponential backoff (1 s, 2 s), error codes `rate_limited | timeout | malformed_output | guardrail | provider_error`, then the row becomes `needs_review`.
- **Guardrails**: summary is one English sentence (no Tamil script, ≤ 40 words); reply may not mention refunds/compensation/money back or claim completed action.
- **Chain 2** `generate_insights`: compact items `{id, sentiment, category, urgency, summary}`, chunks of 80, per-chunk validation, deterministic merge, final validation: unknown IDs → reject, digits in prose → reject, complaint IDs restricted to negative/neutral rows and praise IDs to positive rows, deduplicated, ranked by distinct supporting IDs, exactly three actions when ≥ 3 analysed rows. Empty input → no model call.
- **Providers**: `fixture` (default, `mode=demo`) and `gemini` (lazy import, `max_retries=0` so Unar's retry budget is the only one, temperature 0). `live_gate_problems` requires `UNAR_LIVE_AI_ENABLED=true`, `GOOGLE_API_KEY`, `UNAR_GEMINI_MODEL`, `UNAR_GEMINI_REGION`; otherwise `LiveAIDisabled`.

## Tests

Working directory `backend/`: `.venv/Scripts/python -m pytest tests/test_ai_chains.py -q` → **25 passed**.
Covers the four golden examples, abuse/refund escalation, language detection, word-boundary keywords, review_id absent from prompt and schema, delimiter break-out, prompt injection treated as data, guardrail rejections, retry recovery (429 → malformed → success), retry exhaustion for 429 / timeout / malformed / injected refund promise (3 attempts each), batch order, chain 2 grounding/dedupe/sentiment scope/invented IDs/numbers/three actions/chunking, and the live gate.

Fixture sanity over the 500-row synthetic set (not an accuracy claim): languages English 244 / Tanglish 147 / Tamil 109; urgency high 135 / medium 167 / low 198.

## Unverified / pending

- **Bilingual human evaluation of real model outputs is pending** (no live model approved). Fixture results are rules, not model quality.
- (Superseded 2026-12-23: owner chose OpenAI gpt-4o-mini; see updates below.) Cost per invocation for Gemini is not measured.

## Development tools used

Local only. No model API calls, no MCP calls.

## Update 2026-12-23 (quality pass, lint/type only)

Ruff (project `backend/ruff.toml`) and mypy were introduced in `quality`. Changes in this task's files are mechanical: import order, `datetime.UTC`, removed unused `noqa`, a loop-variable binding in a lambda, a variable rename to avoid type shadowing, `model_validate` for keyword-derived Literal fields, and `type: ignore[attr-defined]` on DML `rowcount`. No behaviour change: backend suite 77 passed on PostgreSQL 16 with 93% coverage afterwards.

## Update 2026-12-23 (quality: golden-set evaluation)

`tests/product/ai_eval.py` (32 hand-labelled synthetic cases + 5 unsafe outputs) found one fixture defect: the Tamil safety keyword "முடி" (hair) prefixed "முடியவில்லை" ("could not"), so Tamil app-payment complaints were flagged HIGH/food safety. Replaced with "தலைமுடி" / "முடி இருந்த"; regression test `test_tamil_could_not_is_not_read_as_hair`. Golden set now 100% field accuracy; demo-200 HIGH count 42 → 39. AI tests: 26 passed.

## Update 2026-12-23 (OpenAI provider)

`UNAR_AI_PROVIDER=openai` adds a `langchain-openai` `ChatOpenAI` adapter (function-calling structured output, SDK retries off, `max_completion_tokens`, optional `UNAR_OPENAI_BASE_URL`, optional temperature). Gate: enabled + `OPENAI_API_KEY` + `UNAR_OPENAI_MODEL` + list prices + ceiling. New `cost_guarded` runnable prices every live call worst-case (characters as tokens + schema + full output allowance) and raises `CostCeilingExceeded` before sending; runtime maps it to `cost_ceiling` and does not retry. Gemini now goes through the same guard. Worst case at $2.50/$10 per Mtok: $0.016 per review, $0.045 per 80-review insights chunk (default ceiling $0.05). No live call has been made.

## Update 2026-12-23 (live OpenAI evaluation, owner-approved spend)

Three owner-approved runs of `ai_eval.py --live` on `gpt-4o-mini` (temperature 0), each at most $0.09:
1. Prompt `2026-12-22.1`: field accuracy 90.6%, HIGH recall 9/11 (FAIL); Tanglish often labelled Tamil.
2. Prompt `2026-12-23.1` (topic definitions, explicit HIGH list incl. scolding/insults/refund/FSSAI, Tanglish word cues) plus 8 held-out cases written before the run and never used for tuning: 96.9%, HIGH 12/14 (FAIL); held-out 100%.
3. Same prompt + rule safety net (`escalate_urgency` in `classify_batch`: multilingual HIGH keyword signals raise urgency to high, never lower it): **98.1%, HIGH 14/14, guardrails 5/5, English summaries 100%: PASS**; held-out 100%, 3/3. Remaining: one topic error, one Tanglish→Tamil label, one over-flagged payment failure.
The fixture provider misses held-out HO-08 (Tamil insult) and HO-02 (topic); left untuned to keep the held-out set honest; affects demo mode only.

## Update 2026-12-23 (owner choices recorded)

`project.json` ai: provider `openai`, model `gpt-4o-mini`, region `OpenAI default` (owner decision); plan regenerated (run `f1a8e542aa661ae6`). The cost guard now prices the whole invocation including every allowed retry, matching INITIAL A6 ("USD 0.05 per chain invocation including retries"); test `test_cost_ceiling_counts_every_allowed_retry`. gpt-4o-mini worst case ≈ $0.003 per review and ≈ $0.008 per insights chunk with 2 retries.

## Update 2026-12-23 (live app test)

Live mode enabled in `backend/.env` by owner request. End-to-end on an isolated DB: 20-row upload classified by gpt-4o-mini in 11 s, 0 failures, all 7 HIGH caught, no reply promised refunds. Weekly report first returned `ai_unavailable`: the `numbers_in_prose` guard rejected the dish name "chicken 65" and review IDs written in prose, identically on every retry (temperature 0). Fix: the guard now ignores real review IDs and numeric phrases copied from input summaries, still rejecting counts, percentages and unknown numbers (`test_insight_prose_may_repeat_real_ids_and_dish_numbers_but_not_metrics`); insights prompt `2026-12-23.2` keeps IDs out of prose. Report then generated: 3 complaints, 3 praises, 3 actions with valid references.
