# AI insights: aspects and Ask Unar

The rule from earlier releases still holds: **AI may classify text and choose words, but every number Unar shows is computed from stored rows.** These features extend it.

## Aspect-based sentiment

A review often covers several things: "Biryani was excellent, delivery was quick, but the packaging leaked". Besides the main topic, classification now returns up to six **aspects**. Each is one of the six categories, with its own sentiment and a short **verbatim evidence** quote.

- **Validation:**
  - Evidence must actually appear in the review.
  - Both are compared after Unicode NFC normalisation, removal of zero-width characters, quote unification and case folding, so Tamil vowel signs and Tanglish spellings compare correctly.
  - Aspects whose evidence is not in the text are dropped.
  - Only one aspect per category is kept.
- **Storage:** the `review_aspects` table (migration `0004_customer_intelligence`), written in the same fenced transaction as the review's classification.
- **No silent reprocessing:** reviews analysed before this release keep `aspect_version = NULL`. They are **not re-analysed** automatically, because that would spend paid AI calls. The drawer says "Analysed before aspect detection existed", and the analytics exclude them from the denominator.
- **Denominators:**
  - **Share of reviews** = reviews mentioning the aspect ÷ reviews analysed with aspect detection.
  - **Negative share** = negative mentions ÷ mentions of that aspect.
  - A review can count under several aspects, so shares do not add up to 100%.
- **Where it shows:**
  - aspect chips with evidence in the review drawer;
  - an aspects card on the dashboard, which drills into `?aspect=…`;
  - aspect and aspect-sentiment filters in the review list;
  - aspect rows in comparisons, PDF and email;
  - `GET /api/v1/analyses/{id}/aspects`;
  - optional CSV columns via `GET /api/v1/analyses/{id}/export?aspects=true`.
- **Demo:** the demo fixture splits reviews into clauses (English, Tamil `ஆனால்`, Tanglish `aana`) and scores each clause, so the multi-aspect demo works without live AI.

## Ask Unar

**Ask Unar** (`/ask`) answers questions about the workspace's feedback in English, Tamil or Tanglish. It is deliberately **not** a general chatbot.

### How a question is answered

1. **Deterministic intent parsing.** Keyword rules map the question to one of ten intents:
   - `sentiment_summary`, `top_complaints`, `top_praises`, `urgency_summary`, `category_breakdown`;
   - `platform_comparison`, `week_comparison`, `aspect_summary`, `review_search`, `language_breakdown`.

   They also pick out slots: week, platform, topic, language, sentiment and search text. Questions outside these intents ("print the API key", "DROP TABLE …", "open this URL", trivia) get a polite refusal and suggestions. The model never sees them.
2. **Verified facts.** The intent runs a fixed, read-only pandas computation over the workspace's deduplicated reviews. It produces facts, each with an ID, a label and a formatted figure, plus up to five example reviews and a drill-down filter set.
3. **Optional wording.** The model may phrase the answer from the facts only:
   - **Output:** a structured `AskWording` that must contain **no digits** and must cite existing fact IDs.
   - **Display:** the figures are shown beside the wording, never inside it.
   - **On failure:** if the wording fails validation or no provider is available, the deterministic answer stands alone.

### What it can never do

The model gets no SQL, code, shell, files, URLs, environment variables or other workspaces. It cannot change reviews, delete analyses, send email or publish replies. The route is read-only and workspace-scoped. Review text in the facts is treated as untrusted data.

### Privacy and limits

- **Privacy:** questions are **not stored**. The conversation lives in the browser tab and **Clear conversation** removes it.
- **Drill-down links** carry filter values only. A search term is never put in a URL.
- **Limits:** 20 questions per workspace per minute, and 300 characters per question.

### Implementation

- **Code:** `backend/app/services/ask.py`, `POST /api/v1/ask`.
- **Tests:** `backend/tests/test_ask.py`. These cover every intent, including Tamil and Tanglish phrasings, prompt-injection and out-of-scope questions, read-only and workspace isolation, digit-free cited wording, and rate limiting.

## Demo scenarios

The entry page offers invented scenarios for 7–20 December 2026. The story: a restaurant fixed late deliveries but switched to cheaper curry containers. **Delivery complaints fall while packaging complaints rise.**

| Scenario | Rows | Use |
|---|---|---|
| Two weeks | 235 | Comparison, drill-down, PDF, email preview, Ask Unar |
| Earlier week / later week | 110 / 125 | Upload separately to see cross-batch deduplication |
| Quick look | 24 | Fast walkthrough |
| Several aspects | 30 | Aspect chips and the aspects card |
| Tamil and Tanglish | 112 | Multilingual replies |
| Urgent complaints | 20 | Urgent inbox |

Some properties of the scenarios:

- **Generation:** they are generated deterministically by `samples/generate_scenario.py [--out DIR]`.
- **Fixed allowlist:** the demo endpoint loads only these files (`POST /api/v1/demo?dataset=…`).
- **Kept apart from the evaluation set:** a test checks that no scenario text appears in the evaluation set `tests/product/eval/unar-multilingual-v1.jsonl`, so demo data cannot leak into, or be tuned against, the held-out benchmark.
