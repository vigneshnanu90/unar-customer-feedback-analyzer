# Demonstration guide (3–5 minutes)

A script for showing Unar (உணர்) in about four and a half minutes. It works in two modes:

- **Offline fixture mode (the default).** No API key and no paid calls. Every analysis runs on the built-in demo
  analyser, and every screen labels it "Demo · sample analysis, not live AI". Say so when you present it.
- **Live AI mode (optional).** With live AI configured ([README](../README.md#live-ai-configuration)), uploaded CSVs
  are analysed by `openai:gpt-4o-mini` and the interface shows a **Live AI** badge. The two-week demo itself always
  uses the demo analyser.

If live AI is unavailable on the day, run the same script in fixture mode and present it as the offline demo
analyser. Never present fixture results as live AI.

## Pre-demo checklist

Do these before the audience arrives. They are not part of the timed sequence.

1. Start the stack: `docker compose -f infra/docker-compose.yml up --build -d`. Wait until
   `docker compose -f infra/docker-compose.yml ps` shows `api` as healthy.
2. Check readiness: `curl http://localhost:8000/health/ready` returns `"status":"ok"`.
3. Open http://localhost:8080 in a fresh browser profile, or clear site data, so the start page shows no earlier
   batches.
4. Check the mode badge. In live mode, `GET /api/v1/sessions/me` reports `ai_mode: live` and the approved model.
   Check `UNAR_AI_MAX_RUN_COST_USD` (default `1.00`): one 36-review upload reserves well under it.
5. Keep [`samples/unar-buildathon-demo.csv`](../samples/unar-buildathon-demo.csv) ready to upload. It holds 36
   invented reviews for 7–20 Dec 2026 in English, Tamil and Tanglish. They appear in no evaluation set.
6. Optional: open [ai-evaluation.md](ai-evaluation.md) and [live-ai-verification.md](live-ai-verification.md) in
   other tabs for the closing step.
7. Close other tabs and notifications. Nothing on screen should show a key or an `.env` file.

## The sequence

| # | Time | Do | Say |
|---|---|---|---|
| 1 | 0:00 | Start page: point at the Tamil tagline and the three languages. | "Restaurant owners get reviews in English, Tamil and Tanglish. Unar (உணர், 'to sense') turns a week of them into what changed and what needs attention." |
| 2 | 0:15 | Point at the mode badge. | "This badge says whether a live model or the offline demo analyser produced what you see." |
| 3 | 0:25 | Click **Explore the two-week demo**. | "Two weeks of invented reviews, analysed by the offline demo analyser." |
| 4 | 0:40 | **Compare weeks:** the headline metrics, then **Most improved: Delivery** and **Most deteriorated: Packaging**. | "Every figure is computed from stored reviews, not generated." |
| 5 | 1:05 | **Ask Unar:** *How did this week compare with last week?* | "A plain answer, backed by verified figures." |
| 6 | 1:25 | Ask *How did Swiggy do this week compared with last week?* | "The platform named in the question stays applied." |
| 7 | 1:40 | Ask *இந்த வாரம் புகார்கள் என்ன?* and click **Open matching reviews**. | "Tamil questions work too, and the link opens exactly the reviews behind the answer." |
| 8 | 2:00 | **Upload CSV:** choose `unar-buildathon-demo.csv` and show the preview (36 valid rows). | "Rows are validated before anything runs. In live mode the worst-case cost is checked before the first call." |
| 9 | 2:15 | Start the analysis and let the progress bar run. | "Each review gets sentiment, category, urgency, language and a one-line English summary." |
| 10 | 2:35 | **Urgent inbox:** open the glass-in-curd-rice review and the peanut-allergy review. | "Safety cases are HIGH in all three languages." |
| 11 | 2:55 | Open the Tamil broken-seal parcel and the Tanglish rider asking for extra money. | "Tampering and abuse are HIGH too, whatever the language." |
| 12 | 3:15 | Open a Tamil review, choose Tamil as the **Reply language** and click **Write a reply**. | "Reply drafts follow the customer's language." |
| 13 | 3:35 | Point out that the reply makes no refund promise and claims no completed action. | "Guardrails block promises the owner never made. If a draft breaks the rules, a safe reply replaces it." |
| 14 | 3:50 | **Weekly reports:** click **Download PDF**. | "The same verified numbers, as a weekly report." |
| 15 | 4:05 | **Settings → Preview email.** | "Once email is set up, the owner gets it every week." |
| 16 | 4:20 | Close on the evaluation tabs. | See "Closing figures" below. Say which figures are live and which come from the offline analyser. |

**Closing figures (say exactly what each one is):**

- **Live, 30 synthetic smoke reviews through the application** (`gpt-4o-mini`, PR #9): 30 of 30 usable, HIGH
  recall and precision 11/11, no accepted unsupported claim.
- **Live, harder meaning sets** (33 and 48 synthetic cases): they fail the smoke thresholds, and the failures are
  documented case by case.
- **Offline demo analyser:** HIGH recall of 93% on the 304-review benchmark and 77% on its held-out split.
- **Human review:** not done yet. No bilingual reviewer has scored the outputs.

## Optional: show that Unar reads claims in context

Upload `samples/unar-live-smoke-30.csv` and open these synthetic reviews:

- **SM-TG-07** "Food la plastic illa, aana rice konjam vegala": no plastic is reported, but the undercooked rice
  keeps it HIGH. A summary that says plastic was found is rejected and retried, never stored.
- **SM-EN-06** "My refund for the cancelled order arrived today": low urgency. A received refund is not a refund
  demand.
- **SM-TA-06** "Refund இன்னும் வரவில்லை": a refund still pending is HIGH.
- **SM-TG-09** "Saapadu super, aana delivery 80 minutes aachu": the summary keeps both the praise and the
  80-minute delivery time.

## If something goes wrong

- **Live AI fails or is not configured:** switch to fixture mode (`UNAR_AI_PROVIDER=fixture`, restart the API and
  worker) and say "this is the offline demo analyser".
- **No Compare data:** the two-week demo is still analysing. Wait a few seconds and reload; the banner shows
  progress.
- **An answer says "latest week with reviews":** this is expected. The demo reviews are from December 2026, so when
  the current calendar week has no reviews Unar answers for the latest week that does, and says so.
- **Upload rejected:** check the file is the unmodified sample. It must be UTF-8 with the header
  `review_id,date,platform,rating,review_text`.

## What not to claim

- The demo analyser is a rule set, not a language model.
- Live AI has been checked on synthetic reviews only (30 smoke, 33 meaning and 48 challenge cases), not on real
  customer reviews. See [live AI verification](live-ai-verification.md).
- All reviews in the demo and the evaluation sets are synthetic. Labels are provisional until an independent
  bilingual reviewer checks them, and human review has not been run.
- No customer testimonials, adoption figures or business outcomes exist. Do not suggest that they do.
