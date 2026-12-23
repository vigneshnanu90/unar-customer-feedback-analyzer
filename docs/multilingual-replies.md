# Multilingual suggested replies

In the review drawer, Unar drafts a reply in **English, Tamil (தமிழ்) or Tanglish**, defaulting to the review's own language. **Unar never posts a reply.** The only way to use one is to copy it, after a person has read it.

## How a draft is made

1. The person picks a language tab and chooses **Write a reply**. Nothing is generated before that.
2. The server builds the prompt from:
   - the review, enclosed in a `<review>` block as untrusted data;
   - its stored analysis (sentiment, urgency, topic);
   - a language instruction.
   The model returns a structured `ReplyDraftOutput` (20–900 characters).
3. **Guardrails** (`backend/app/ai/guards.py: check_reply`) reject a draft that:
   - **promises refunds, free food or compensation**, in English, Tamil script or Tanglish (for example `பணம் திரும்ப`, `இலவச`, `panam thirumba`, `free-aa`);
   - contains **phone numbers, email addresses or links**;
   - is in the **wrong language**:
     - Tamil needs at least half its letters in Tamil script;
     - English allows no Tamil script and almost no Tanglish markers;
     - Tanglish must be romanised Tamil, with no Tamil script.

   A rejected draft becomes `failed`, and the person can try again.
4. The draft is cached per review and language, with a **fingerprint** covering:
   - review text, rating and platform;
   - classification;
   - language, provider and prompt version.

   If any of these change, the draft is marked **stale** and the drawer suggests writing it again.

## Edits

A person's edit is stored **separately** from the generated text (`edited_text` vs `generated_text`). The drawer shows "Edited by you" and offers **Use generated text** to drop the edit. Writing again replaces the generated text only. Edits are limited to 2,000 printable characters.

## Concurrency and limits

- **Single flight:** one draft per review and language is written at a time. A second request while one is running gets `409 reply_in_progress`, and the drawer waits for the first.
- **Rate limits:**
  - 30 drafts per workspace per minute;
  - writing the same draft again has a 10-second cooldown.

  Either limit returns `429`.
- A review that isn't analysed yet, or that failed analysis, cannot get a reply (`409`).

## Demo and live mode

- **Demo mode** (fixture provider) uses hand-written templates in all three languages. Replies are labelled "Demo reply from a template, not live AI".
- **Live mode** uses the configured provider only when `UNAR_LIVE_AI_ENABLED=true`. Each reply shows which provider wrote it.
- **No provider available:** the drawer says replies can't be written right now (`503 ai_unavailable`).
- The reply written during the original analysis, in the review's language, stays visible until a draft replaces it.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/reviews/{id}/replies` | Drafts for every language (`not_generated` when absent) |
| POST | `/api/v1/reviews/{id}/replies` | `{language: "English"\|"Tamil"\|"Tanglish"\|"original", regenerate}` |
| PUT | `/api/v1/reviews/{id}/replies/{language}` | `{text}` saves an edit; `{text: null}` clears it |

The implementation is in `backend/app/services/replies.py`, `backend/app/ai/prompts.py` (`reply_prompt`) and `backend/app/ai/fixture_intel.py`. The tests are in `backend/tests/test_replies.py` (including a threaded single-flight test) and `frontend/src/test/intelligence.test.tsx`.
