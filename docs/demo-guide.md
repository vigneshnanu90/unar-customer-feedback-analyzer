# Five-minute demonstration guide

A script for showing Unar (உணர்) in five minutes. It needs no API key and makes no paid calls. Everything runs on
the built-in demo analyser, and every screen labels it "Demo · sample analysis, not live AI".

## Before you start (not part of the five minutes)

1. Start the stack: `docker compose -f infra/docker-compose.yml up --build -d`, then wait until
   `docker compose -f infra/docker-compose.yml ps` shows `api` as healthy (see the [README](../README.md#quick-start)).
2. Open http://localhost:8080 in a fresh browser profile, or clear site data, so the start page shows no earlier
   batches.
3. Keep [`samples/unar-buildathon-demo.csv`](../samples/unar-buildathon-demo.csv) ready to upload. It holds 36
   invented reviews for 7–20 Dec 2026 in English, Tamil and Tanglish. They appear in no evaluation set.
4. Optional: open [`docs/ai-evaluation.md`](ai-evaluation.md) in a second tab for the closing minute.

## The script

| Time | Do | Say |
|---|---|---|
| 0:00 | Start page: point at the Tamil tagline and the three languages. Click **Explore the two-week demo**. | "Restaurant owners get reviews in English, Tamil and Tanglish. Unar turns a week of them into what changed and what needs attention." |
| 0:40 | The **Compare weeks** page opens. Show the headline metrics, then **Most improved: Delivery** and **Most deteriorated: Packaging**. | "Week over week, delivery complaints fell and packaging complaints rose. Every figure is computed from stored reviews, not generated." |
| 1:20 | Open **Ask Unar** and ask *How did this week compare with last week?* Then ask *How did Swiggy do this week compared with last week?* | "Questions get a plain answer backed by verified figures. A platform named in the question stays applied, so the second answer covers Swiggy only." |
| 2:00 | Ask *இந்த வாரம் புகார்கள் என்ன?* (this week's complaints, in Tamil) and click **Open matching reviews**. | "Tamil questions work too. The link opens exactly the reviews behind the answer." |
| 2:30 | **Upload CSV**: choose `unar-buildathon-demo.csv`, show the preview (36 valid rows), then start the analysis. | "Any restaurant can upload its own export. Rows are validated before anything runs." |
| 3:10 | **Urgent inbox**: open the glass-in-curd-rice review, the peanut-allergy review, the Tamil broken-seal parcel and the Tanglish rider asking for extra money. | "Safety and abuse cases are flagged HIGH in all three languages, each with a one-line English summary." |
| 3:50 | Open a Tamil review, choose Tamil as the **Reply language** and click **Write a reply**. Point out that it makes no refund promise. | "Reply drafts follow the customer's language, and guardrails block promises the owner never made." |
| 4:20 | **Weekly reports**: click **Download PDF**. Then, in **Settings**, click **Preview email**. | "The owner gets the same numbers as a weekly report and, once email is set up, a weekly email." |
| 4:40 | Close on the evaluation tab: HIGH recall of 93% on the benchmark, 77% on held-out reviews and 96% on a frozen 60-case challenge set. Precision is 100% on all three. | "We report the held-out and challenge numbers because the rules were tuned only on the development split. Live-model quality is measured separately, with approved spend." |

## If something goes wrong

- **No Compare data:** the two-week demo is still analysing. Wait a few seconds and reload; the banner shows
  progress.
- **An answer says "latest week with reviews":** this is expected. The demo reviews are from December 2026, so when
  the current calendar week has no reviews Unar answers for the latest week that does, and says so.
- **Upload rejected:** check the file is the unmodified sample. It must be UTF-8 with the header
  `review_id,date,platform,rating,review_text`.

## Optional: show that Unar reads claims in context

To show careful reading, upload `samples/unar-live-smoke-30.csv` and open these reviews. Each one was written for
this check (synthetic).

- **SM-EN-06** "My refund for the cancelled order arrived today": low urgency. A received refund is not a refund
  demand.
- **SM-TG-07** "Food la plastic illa, aana rice konjam vegala": no plastic is reported, but the undercooked rice
  keeps it HIGH.
- **SM-EN-08** (sesame allergy note ignored): HIGH, and the summary says the instruction was ignored without
  claiming a reaction.
- **SM-TG-09** "Saapadu super, aana delivery 80 minutes aachu": the summary keeps both the praise and the
  80-minute delivery time.

## What not to claim

- The demo analyser is a rule set, not a language model. Live AI is supported but disabled by default. It has been
  checked only on 30 synthetic reviews ([live AI verification](live-ai-verification.md)), not on the benchmark and
  not by a human reviewer.
- All reviews in the demo and the evaluation sets are synthetic. Labels are provisional until an independent
  bilingual reviewer checks them.
