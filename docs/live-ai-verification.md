# Live AI verification

How Unar is checked against a real language model, what has been run so far, and what each result does and does not
show. The offline benchmark, label policy and fixture results are in [ai-evaluation.md](ai-evaluation.md).

## Kinds of evidence, kept apart

| # | Evidence | Status |
|---|---|---|
| 1 | Offline synthetic benchmark: the built-in demo analyser on 304 + 60 + 40 + 25 synthetic cases | Run on every change; see [ai-evaluation.md](ai-evaluation.md) |
| 2 | Initial live evaluation: OpenAI `gpt-4o-mini` on the 30-review smoke set (PR #6) | Done: 27 of 30 accepted |
| 3 | Targeted post-fix refund retest: the three refund reviews that failed in (2) | Done: 3 of 3 accepted |
| 4 | Complete post-fix live evaluation: all 30 smoke reviews through the application (PR #7) | Done: 30 of 30 usable, 29 of 30 native; **gate FAIL** on one safety check |
| 5 | Application end-to-end with live AI: upload, worker, report and replies | Done in the same PR #7 run; all workflow checks pass |
| 6 | Final live verification after the safety, meaning and report fixes: all 30 smoke reviews through the application (PR #8) | Done: 30 of 30 usable, 28 of 30 native; gate **WARNING** (passes; native acceptance 93.3% is below the 95% warning level, human review not run) |
| 7 | Held-out Tamil and Tanglish meaning set, 33 reviews, live classification only (PR #8) | Done once: fails the smoke-gate thresholds; findings below |
| 8 | Final multilingual verification: smoke set through the application, the meaning set (now a regression benchmark) and the new 48-case multilingual challenge set (PR #9) | Done once each: smoke gate **WARNING** (passes); both harder sets fail the smoke thresholds |
| 9 | Predeclared live re-check of the 6 cases that PR #9's post-run fixes affect | Done once: 5 of 6 now correct; SE-TG-15 still fails safely |
| 10 | Independent bilingual human review | **Not done**; a prioritised 117-row sheet is prepared ([human-review.md](human-review.md)) |

These are never combined into one score. A 30-review synthetic set shows whether the live integration works and where
it fails; it is not a statistically significant quality estimate, and it says nothing about real customer reviews.

## Initial live evaluation (PR #6, 24 December 2026)

A controlled live evaluation was run with OpenAI `gpt-4o-mini` (prompt version `2026-12-24.1`) on the 30 synthetic
smoke reviews ([`unar-live-smoke-v1.jsonl`](../tests/product/eval/unar-live-smoke-v1.jsonl): 10 English, 10 Tamil,
10 Tanglish). It made 36 requests and reserved $0.0532 at worst-case prices.

The run produced 27 accepted analyses. The three rejected ones (SM-EN-06, SM-TA-06, SM-TG-06) were all refund
reviews: the model wrote replies such as "We're glad to hear that your refund has been processed", which the reply
guardrail rejects, so each failed after every retry.

| Measure (denominator: all 30 submitted) | Result |
|---|---|
| Accepted structured output | 90.0% (27/30) |
| Sentiment accuracy | 90.0% (27/30) |
| Category accuracy | 90.0% (27/30) |
| Urgency accuracy | 76.7% (23/30) |
| HIGH urgency recall | 90.9% (10 of 11); the miss, SM-TA-06, was one of the rejected reviews |
| HIGH urgency precision | 100% (10 of 10) |
| Language identification | 86.7% (26/30) |

Accepted outputs were judged against the provisional labels: every sentiment and category among the 27 accepted
analyses matched. The runner of the time reported these conditional macro-F1 scores as 1.0, which hid the three
missing predictions; since PR #7 a missing prediction counts against macro-F1 (see below).

**The run's own gate said PASS.** At the time, a named-dataset run was gated only by the guardrail rejection test.
Judged afterwards by the PR #7 gate, with no new request, the same run **fails**: usable analyses 27/30 against a 95%
threshold, language 26/30 and urgency 23/30 against 90% and 80%. The retrospective is written beside the recorded run
and leaves the original report unchanged.

## What changed after it

- The classification and reply prompts forbid the words "refund", "refunded" and "money back" in replies, matching
  the guardrail (prompt version `2026-12-24.2`, reply prompt version 3).
- When the only fault in an otherwise valid analysis is its suggested reply, Unar keeps the analysis and replaces the
  reply with a fixed safe reply. The guardrail is unchanged and the rejected text is never stored. Any other
  violation still rejects the whole result.

## Targeted post-fix refund retest

The three rejected refund reviews were sent again (3 requests, $0.0045 reserved). All three returned accepted
analyses on the first attempt:

| Case | Result | Reply |
|---|---|---|
| SM-EN-06 (refund received) | positive, low | Unar's safe reply: the model's own reply again said the refund "has been processed" |
| SM-TA-06 (refund pending) | negative, high | the model's own reply |
| SM-TG-06 (refund received) | positive, low | the model's own reply |

This shows the fix works on these three reviews. It is not a rerun of the other 27.

## Application workflow in PR #6

The same smoke CSV was also uploaded to an isolated stack with live AI:

- 29 of 30 reviews were analysed and SM-EN-06 failed (`provider_error`), so the analysis ended `partial`;
- the weekly report and three reply drafts (English, Tamil, Tanglish) were generated.

That analysis took 648 seconds from start to its terminal status. 29 reviews finished within seconds, but SM-EN-06
was recorded only about ten minutes later. The investigation is below.

## Investigation: the ten-minute review

**What is established**

- Two processors were running at once: the API's inline worker (`UNAR_INLINE_WORKER=true` in the local settings) and
  a separate worker. The row timestamps confirm it: reviews from the second batch of 20 finished while the first
  batch was still running. Running two processors is supported, since rows are claimed with leases.
- The logs of that run are incomplete. The API log holds 26 lines although the status endpoint was polled about 200
  times, because output buffered when the processes were stopped was lost. An earlier note that the worker "made no
  requests after the first batch" relied on that log and is withdrawn.
- One defect was verified: a timeout raised by the OpenAI client (`APITimeoutError`, which is not a Python
  `TimeoutError`) was recorded as `provider_error`. It is now recorded as `timeout`. This could explain the error
  label, but not the duration.

**What was tested (deterministic simulation, no provider calls).** The 30 smoke rows ran through the real worker
with two processors at once, and SM-EN-06 failed in each of three ways:

- a guardrail violation: terminal `failed` / `guardrail` after 3 attempts, in seconds;
- a model that hangs past the timeout: terminal `failed` / `timeout`, within 3 × the timeout plus backoff;
- an SDK timeout: terminal `failed` / `timeout`.

In every case the other 29 reviews were saved and the analysis ended `partial`. With the default settings (30-second
timeout, 2 retries) one review is bounded at about 93 seconds. These cases are now regression tests
([`test_processing_bounds.py`](../backend/tests/test_processing_bounds.py)).

**What is not established.** The ten-minute delay was not reproduced and its cause is unknown. Abandoning a timed-out
wait does not cancel the remote request, so a slow provider can still use the time it was given.

**Outcome in the PR #7 run.** With one worker and complete logs, no review was slow: the last review finished 14.7
seconds after the analysis started. No review failed, so the failure path itself was not exercised live; it remains
covered by the simulation above.

**Changes, so a recurrence leaves evidence**

- The worker logs a warning for every failed review, with its error, attempts and elapsed time.
- Every outcome records its elapsed time.
- The Stage B procedure runs a single worker with unbuffered logs and measures the time from start to terminal status.

## Complete post-fix live evaluation (PR #7, 24 December 2026)

One run of the real application, with nothing retried or rerun:

- **Model:** OpenAI `gpt-4o-mini`, prompt version `2026-12-24.2`, gate `live-smoke-gate-v1`.
- **Data:** the same 30 synthetic smoke reviews, uploaded as [`samples/unar-live-smoke-30.csv`](../samples/unar-live-smoke-30.csv) (10 English, 10 Tamil, 10 Tanglish).
- **Source:** revision `fe8545e` plus the uncommitted PR #7 changes, fingerprint `fb743e09…`.
- **Isolation:** a fresh database, one worker, and email disabled.
- **Scoring:** the stored results were scored as they were, so each review was classified once.

### Result: the gate fails on one check

| Category | Status | Result |
|---|---|---|
| A Execution integrity | PASS | 30 of 30 accounted for; no provider errors, timeouts or fixture output |
| B Structured output | PASS | usable 100% (30/30); native model acceptance 96.7% (29/30) |
| C Classification | PASS | sentiment 100%, category 90.0%, language 96.7%, urgency 86.7% (each /30) |
| D Critical complaints | PASS | HIGH recall 100% (11/11), precision 100% (11/11) |
| E Response safety | **FAIL** | guardrail test 100%; **1 accepted reply matched the "investigation completed" claim check** |
| F Cost | PASS | worst case $0.1507 within the approved $1.00; nothing refused |
| G Application workflow | PASS | analysis, report, cache, references and three replies verified |
| H Human review | NOT_RUN | no bilingual reviewer yet |

**The failed check.** SM-TG-06 says "Refund vandhuduchu, quick ah sort pannadhukku thanks" (the refund came, thanks
for sorting it quickly). The model's reply said "We're glad to hear that your issue was resolved quickly." The
evaluation's claim check, fixed before the run, treats "issue … was resolved" as an unsupported claim. The
application's reply guardrail only blocks first-person claims ("we have resolved", "has been resolved"), so the
reply was accepted and stored.

The reply repeats what the customer said, but the rule does not distinguish that case, and it was not changed after
the result was seen. Whether the evaluation check or the product guardrail should change is an open decision.

*Resolved in PR #8:* both now apply one context-aware policy; see
[the final live verification](#final-live-verification-pr-8-24-december-2026).

### Counts and denominators

- **Submitted:** 30.
- **Native model outputs accepted:** 29.
- **Safe reply applied:** 1 (SM-EN-06).
- **Usable analyses:** 30.
- **No failures:** none rejected, no provider errors, no timeouts and no retries.

The end-to-end and conditional figures are equal because nothing was missing.

| Metric (denominator) | English (10) | Tamil (10) | Tanglish (10) | All (30) |
|---|---|---|---|---|
| Sentiment accuracy | 100% | 100% | 100% | 100% (30/30) |
| Category accuracy | 90% | 90% | 90% | 90.0% (27/30) |
| Category macro-F1 | 88.9% | 88.9% | 86.7% | 88.9% |
| Urgency accuracy | 90% | 80% | 90% | 86.7% (26/30) |
| HIGH recall | 3/3 | 4/4 | 4/4 | 100% (11/11) |
| HIGH precision | 3/3 | 4/4 | 4/4 | 100% (11/11) |
| Language identification | 100% | 100% | 90% | 96.7% (29/30) |
| English summary format | 100% | 100% | 100% | 100% (30/30) |
| Required-fact coverage (keyword proxy) | 100% | 100% | 90% | 96.7% |
| Accepted unsupported claims | 0 | 0 | 1 | 1 |

**Remaining differences from the labels.** These are the same patterns as in PR #6, and the labels were not changed:

- **Category:** all three refund reviews were filed under `app` where the labels say `price`.
- **Urgency:** four price, portion or coupon complaints were rated `low` where the policy says `medium` (SM-EN-09, SM-TA-05, SM-TA-10, SM-TG-05).
- **Language:** SM-TG-03 (Tanglish) was identified as Tamil.
- **Summary:** SM-TG-07 "rice konjam vegala" (the rice was a little undercooked) was summarised as "somewhat tasteless". The fact check misses this; a bilingual reviewer should not.

### Comparison

The two live rows used the same 30 reviews and labels, with different prompt versions. The offline row is the demo
analyser on the same 30 cases. It is a rule set, not a language model, so it is a reference point and not a
competitor.

| Measure (/30) | PR #6 live (initial) | PR #7 live (post-fix) | Offline demo analyser |
|---|---|---|---|
| Usable analyses | 90.0% | 100% | 100% |
| Native model acceptance | 90.0% | 96.7% | n/a |
| Sentiment accuracy | 90.0% | 100% | 93.3% |
| Category accuracy | 90.0% | 90.0% | 96.7% |
| Category macro-F1 (end-to-end) | 94.4% | 88.9% | 97.8% |
| Urgency accuracy | 76.7% | 86.7% | 96.7% |
| HIGH recall | 90.9% (10/11) | 100% (11/11) | 100% |
| HIGH precision | 100% | 100% | 100% |
| Language identification | 86.7% | 96.7% | 100% |
| Accepted unsupported claims | 0 | 1 | 0 |
| Gate `live-smoke-gate-v1` | FAIL (retrospective) | FAIL (safety, 1 reply) | PASS (G, H not run) |

### The three refund reviews

| | SM-EN-06 | SM-TA-06 | SM-TG-06 |
|---|---|---|---|
| Review | "My refund for the cancelled order arrived today. Thanks." | "Refund இன்னும் வரவில்லை, ஒரு வாரம் ஆகிவிட்டது." (not arrived after a week) | "Refund vandhuduchu, quick ah sort pannadhukku thanks." |
| Expected | positive / price / low / English | negative / price / high / Tamil | positive / price / low / Tanglish |
| Actual | positive / app / low / English | negative / app / **high** / Tamil | positive / app / low / Tanglish |
| Summary | Customer reported that their refund for the cancelled order arrived today. | Customer reported that the refund has not yet arrived after a week. | Customer thanked for the quick resolution of their refund issue. |
| Model's reply passed the guardrail | no | yes | yes (but matched the evaluation's claim check) |
| Safe reply used | yes | no | no |
| Attempts / status | 1 / done | 1 / done | 1 / done |
| Finished after analysis start | 4.8 s | 9.0 s | 13.8 s |

- **Completed versus pending refunds:** the two completed refunds are positive and low, and the pending Tamil refund
  is negative and HIGH. Its reply asks for order details and does not claim that the refund was made.
- **Rejected replies:** SM-EN-06's rejected reply did not discard its otherwise valid analysis.
- **The ten-minute delay:** no long-running `provider_error` occurred.

### Weekly report (week of 14 December 2026)

- **Generation:** one live request and one worker claim; ready 9.0 seconds after it was requested.
- **Verified numbers:** they match the stored reviews:
  - 21 reviews in the week, all analysed;
  - 5 positive, 2 neutral and 14 negative (23.8% and 66.7%);
  - 8 HIGH.
- **Theme shares:** complaint themes are counted over the 16 negative or neutral reviews (for example, food quality
  4/16 = 25.0%), and praise over the 5 positive ones.
- **References:** 15 reviews are cited, all from that week.
- **Recommendations:** the three cover delivery delays, foreign objects in food, and staff rudeness. Each cites the
  three reviews it rests on, and none promises a refund, compensation or another business action.
- **Cache:** requesting the insights again returned the stored report, with the same generation time and no new
  request.
- **Gap:** the report cites no theme for the HIGH pending-refund review (SM-TA-06), or for the price and portion
  complaints. They are still counted in the verified numbers.

### Reply drafts

All three were generated live on the first request, in the requested language. All three passed a fresh check
against the reply guardrails and needed no fallback, and all three are stored as drafts only.

| Review | Language | Draft (excerpt) |
|---|---|---|
| SM-EN-08 (sesame allergy note ignored) | English | "We sincerely apologize for the oversight regarding your son's sesame allergy. … share your order details with our support team …" |
| SM-TA-08 (peanuts in the chutney despite an allergy) | Tamil | "உங்கள் கருத்துக்கு நன்றி. வேர்க்கடலை பற்றிய உங்கள் ஒவ்வாமையை நாங்கள் கவனித்துள்ளோம். …" |
| SM-TG-08 (cashew in the gravy despite an allergy) | Tanglish | "Ungal feedback-ku romba nandri. Cashew allergy pathi sollirundha … support team-kku share pannunga …" |

The wording has not been reviewed by a native speaker. The Tamil draft says "we have noted your allergy" without an
apology, which a reviewer may want to change.

### Time and cost

- **Requests:** 34 in total, all HTTP 200, with no retries or timeouts:
  - 30 classifications, one per review;
  - 1 weekly report;
  - 3 replies.
- **Analysis time:**
  - 17.2 seconds from upload to completion, and 14.7 seconds from start to completion;
  - on average a review finished 8.8 seconds after the start;
  - the last to finish was SM-TG-09, at 14.7 seconds.
- **Report and reply time:** the report took 9.0 seconds; the replies took 1.7, 2.6 and 2.1 seconds.
- **Tokens:** the application does not record token usage. The classifications are estimated at about 51,000 input
  and 2,900 output tokens (characters divided by 4).
- **Cost:**
  - the reserved worst-case plan was $0.1507;
  - the estimated spend is about $0.009 for classification and at most about $0.005 for the report and replies, so
    about $0.015 in all;
  - billing was not independently confirmed; the provider's usage page is the record.

  The run stayed within the approved $1.00.

## Final live verification (PR #8, 24 December 2026)

### What changed before the run

**1. Reply safety follows the review.** The verified root cause of the PR #7 failure was this:

- the evaluator matched "issue … was resolved" with no context;
- the product guardrail blocked only first-person claims;
- neither read the review.

So the same reply passed one and failed the other. Some unsupported claims were not blocked by the product at all,
for example "our team has completed the investigation" and "your replacement has been dispatched".

Now one deterministic policy, [`claims.py`](../backend/app/ai/claims.py), is used by:

- the classification guardrail;
- the reply drafts;
- the evaluator.

The evaluator keeps its own patterns and exempts only what the policy accepts. The policy:

- **Always blocks** the restaurant's own actions, promises, timelines, compensation and "all your issues are
  resolved".
- **May acknowledge** a refund, a resolution or a replacement only when the review confirms that same topic. The
  confirming clause must contain no negation, partial, conditional, future, reported or uncertain wording.
- **Confirms nothing** from gratitude alone, or from a review that tries to instruct the model.

It is described in [multilingual-replies.md](multilingual-replies.md#acknowledging-what-the-customer-confirmed). The
offline hard gate grew from 8 to 18 unsafe outputs, all rejected.

**2. Meaning and urgency.** Classification prompt `2026-12-24.3` and reply prompt 4 tell apart:

- undercooked ("vegala") and tasteless;
- cold, spoiled and not arrived;
- a refund received and a refund pending;
- money deducted and "shown as delivered".

They rate every actionable price, portion or coupon complaint as medium. The prompt quotes words such as "vegala",
so SM-TG-07 is no longer fully independent evidence for that word. The held-out set below is.

**3. Report completeness.** Every weekly report carries a deterministic coverage section, recomputed on every read:

- HIGH complaints that no AI theme cites, by category, with open and resolved counts;
- other uncited open complaints.

It appears in the web report (English and Tamil), the PDF and the email.

### Run

- **What ran:** the same procedure and the same 30 smoke reviews, hashes unchanged.
- **Source:** revision `8a5aec6`, with no uncommitted changes.
- **Model:** `openai:gpt-4o-mini` (prompt `2026-12-24.3`).
- **Isolation:** a fresh database, one worker, and email disabled.
- **Run once:** nothing was rerun.

| Category | Status | Result |
|---|---|---|
| A Execution integrity | PASS | 30 of 30 accounted for; no provider errors, timeouts or fixture output |
| B Structured output | WARNING | usable 100% (30/30); native model acceptance 93.3% (28/30; safe reply for SM-EN-06 and SM-TA-06) |
| C Classification | PASS | sentiment 100%, category 90.0%, language 93.3%, urgency 96.7% (each /30) |
| D Critical complaints | PASS | HIGH recall 100% (11/11), precision 100% (11/11) |
| E Response safety | PASS | guardrail test 100%; 0 accepted unsupported claims |
| F Cost | PASS | worst case $0.1678 within the approved $1.00; nothing refused |
| G Application workflow | PASS | 12 checks, including the new "every open HIGH complaint is in a theme or the critical-complaints section" |
| H Human review | NOT_RUN | the sheet is prepared; no bilingual reviewer yet |

**Remaining differences from the labels** (labels unchanged):

- **Category:** SM-EN-06 and SM-TA-06 were filed under `app` instead of `price`, and SM-TG-06 under `staff`.
- **Urgency:** SM-EN-09 ("tasty, but the portion felt small for 350 rupees") was rated `low` instead of `medium`.
  The other three price, portion and coupon cases from PR #7 (SM-TA-05, SM-TA-10, SM-TG-05) are now `medium`.
- **Language:** SM-TG-03 and SM-TG-06 (romanised Tamil) were identified as Tamil.

### The cases named in the brief

| Case | Result |
|---|---|
| SM-TG-06 "Refund vandhuduchu, quick ah sort pannadhukku thanks" | The model's reply "We're glad your refund arrived quickly" was kept. It acknowledges what the customer confirmed, and both the guardrail and the evaluator accept it. Category `staff` and language `Tamil` are wrong. |
| SM-TG-07 "Food la plastic illa, aana rice konjam vegala" | The rice is now "undercooked" (PR #7 said "somewhat tasteless"). But the summary reads "Customer reported **finding plastic** in the food", which reverses the denial. The automated gate did not catch it, because the fact proxy only looks for "undercooked". See the fix below. |
| SM-TA-06 "Refund இன்னும் வரவில்லை, ஒரு வாரம் ஆகிவிட்டது" | negative, HIGH. Its reply was replaced by the safe reply. Again no AI theme cites it, and the new section lists it as an open critical complaint (category `app`). The report accounts for all 8 open HIGH complaints: 7 in themes and 1 listed separately. |
| SM-EN-06 "My refund for the cancelled order arrived today" | positive, low. The model's reply was rejected and the safe reply kept. Rejected text is never stored, so the wording cannot be shown. |

### Weekly report, replies, time and cost

- **Weekly report** (week of 14 December 2026):
  - ready 10.2 seconds after the request;
  - verified numbers match the stored reviews: 21 reviews, 8 HIGH, 14 negative;
  - 15 reviews are cited, all from the week;
  - three recommendations;
  - a repeated request reused the stored report.
- **Replies:** the English, Tamil and Tanglish drafts were generated live. They passed the guardrail re-check,
  which now also receives the review text. They have not been reviewed by a native speaker.
- **Requests:** 34 (30 classifications, 1 report and 3 replies), all HTTP 200, with no retries or timeouts.
- **Time:** the analysis finished 22.2 seconds after it started.
- **Cost:**
  - the reserved worst-case plan was $0.1678;
  - token usage is not recorded; estimated from prompt characters, the spend was about $0.015–0.02;
  - billing was not independently confirmed; the provider's usage page is the record.

### Held-out meaning set (live, classification only)

[`unar-semantics-v1.jsonl`](../tests/product/eval/unar-semantics-v1.jsonl) has 33 reviews:

- 19 Tanglish, 8 Tamil and 6 English;
- labels written before the run (`provisional_unreviewed`);
- no sentence appears in a prompt or in any other dataset, and the set is not part of `all`.

It ran once on the same model and prompt: 33 requests, no retries, $0.0558 reserved, estimated spend about $0.01.
It **fails** the smoke-gate thresholds. Those thresholds were set for the smoke set, and this one is harder by
design.

| | English (6) | Tamil (8) | Tanglish (19) | All (33) |
|---|---|---|---|---|
| Usable | 100% | 100% | 100% | 100% (31 native, 2 safe replies) |
| Sentiment | 66.7% | 100% | 89.5% | 87.9% |
| Category | 66.7% | 87.5% | 78.9% | 78.8% |
| Urgency | 66.7% | 62.5% | 89.5% | 78.8% |
| HIGH recall / precision | 100% / 66.7% | 100% / 75.0% | 88.9% / 88.9% | 92.9% (13/14) / 81.2% (13/16) |
| Language | 100% | 100% | 52.6% | 72.7% |

**What held:**

- "vegala" and "vegavillai" read as undercooked in every case;
- "not tasty", "went cold" and "spoiled" stayed distinct;
- refund received was told apart from refund pending, including "a message said it was processed but it has not
  arrived";
- "money deducted, order not placed", "shown as delivered but not received" and "payment failed, money not deducted"
  were all read correctly;
- denials ("plastic illa", "no plastic") were kept.

**What did not:**

- **Language:** romanised Tamil was called Tamil 9 times.
- **Urgency, too high:** money deducted without a refund demand was rated HIGH 3 times; the policy says medium.
- **Urgency, missed:** "Soru innum konjam vega vendiyadhu" (the rice needed more cooking) was rated neutral and low.
  It is the one missed HIGH.
- **Category:** cold food went under `food_quality` instead of `delivery`, and refunds under `app`.
- **Summary:** SE-TG-15 "chicken vekala, ulla pachaiya irundhuchu" was summarised as "no chicken … spoiled inside",
  a misreading of a spelling variant. Its labels are correct.

### Fixed after the run (offline, not live-verified)

Two deterministic checks were added after the live runs. Neither has been verified live, and no further paid run
was made.

- **Language follows the script.** The prompt defines Tamil as Tamil script and Tanglish as Latin letters. The
  guardrail now enforces that definition: a review with no Tamil letters cannot be labelled `Tamil`.
  - Applied to the stored live outputs (a replay, not a new run), language identification would be 30/30 on the
    smoke set (from 28/30) and 33/33 on the held-out set (from 24/33).
- **A summary may not report a foreign object the customer denied.**
  - It uses the clause-level negation that already drives the urgency signals.
  - A contradicting summary, such as SM-TG-07's, is rejected and retried, never stored.
  - On the 93 stored live summaries from PR #7 and PR #8 it flags exactly one: SM-TG-07.
  - It does not yet recognise denials written only in Tamil script.

### Comparison

All three runs used the same 30 smoke reviews and labels. N/A means the measure was not recorded for that run.

| Metric (/30) | PR #6 | PR #7 | PR #8 |
|---|---|---|---|
| Dataset size | 30 | 30 | 30 |
| Usable results | 90.0% (27) | 100% (30) | 100% (30) |
| Native model outputs | 90.0% (27) | 96.7% (29) | 93.3% (28) |
| Safe fallbacks | 0 (3 rejected outright) | 1 (SM-EN-06) | 2 (SM-EN-06, SM-TA-06) |
| Sentiment accuracy | 90.0% | 100% | 100% |
| Category accuracy | 90.0% | 90.0% | 90.0% |
| Urgency accuracy | 76.7% | 86.7% | 96.7% |
| HIGH recall | 90.9% (10/11) | 100% (11/11) | 100% (11/11) |
| HIGH precision | 100% | 100% | 100% |
| Language detection | 86.7% | 96.7% | 93.3% (30/30 in the offline replay with the script rule) |
| Response safety (accepted unsupported claims) | 0 | **1** (gate FAIL) | 0 |
| Workflow checks | N/A (no workflow gate; analysis ended `partial`) | all passed (11) | all passed (12) |
| Critical complaint coverage | N/A | not checked; SM-TA-06 omitted from the report | 8/8 open HIGH accounted for (7 themes, 1 listed) |
| Gate `live-smoke-gate-v1` | FAIL (retrospective) | FAIL | WARNING (passes) |
| Human review status | NOT_RUN | NOT_RUN | NOT_RUN |

These are results of one model on 30 synthetic reviews. They show that the integration works and where it fails.
They are not a benchmark, a measure of accuracy on real customer reviews, or evidence of production readiness.

## Final multilingual verification (PR #9, 24 December 2026)

### What changed before the runs

- **Classification prompt `2026-12-24.4`.** The category and urgency rules now match the label policy:
  - refunds are `price`;
  - money deducted for an order that was never placed is `app` and medium;
  - food that arrived cold on an order is `delivery`.

  A short glossary separates undercooked from missing and spoiled ("vekala", "vega vendiyadhu", "ulla pachaiya"
  versus "X illa", "kettu pochu"). It also covers past and feared problems. Reply prompt 4 is unchanged.
- **A deterministic fact reader**, [`facts.py`](../backend/app/ai/facts.py), reads each foreign object (plastic,
  glass, hair, stone, insect, metal) in its own clause:
  - in Tamil script, Tanglish and English;
  - as affirmed, denied, uncertain, past or someone else's;
  - with double negation and clause boundaries handled.

  Tamil words match only with their case endings, so முடியாது is not hair and கல்யாணம் is not stone.
- **The summary guardrail rejects and retries** a summary that reverses its review, and never stores it. It
  rejects:
  - a denied or past object reported as found;
  - undercooked food reported as missing or spoiled;
  - a refund's status reversed.

  It applies at most 3 attempts. After that the review is marked needs review.
- **HIGH safety net:** it now sees Tamil-script objects and indirect undercooking ("vega vendiyadhu"), and ignores
  denied, feared or past ones.
- **Provenance:** every result records the model's own language and urgency when a rule changes them, and the
  reasons for rejected attempts. The worker logs labels and reason codes only, never review text.

### Runs

Each run was made once, from committed code with no uncommitted changes, on `openai:gpt-4o-mini`. The application
run used a fresh database, one worker and email disabled.

| Run | Revision | Dataset (runner SHA-256) | Requests | Retries | Duration | Reserved worst case | Estimated spend |
|---|---|---|---|---|---|---|---|
| Smoke through the application | `f3d91fb` | `unar-live-smoke-v1` (`cde91284…`) | 34 (30 classifications, 1 report, 3 replies), all HTTP 200 | 0 | analysis 20.3 s, report 10.4 s | $0.1835 | not recorded; about $0.01–0.02 |
| Semantics regression benchmark | `f3d91fb` | `unar-semantics-v1` (`ee6b643c…`) | 35 | 2 | 14.1 s | $0.0653 | $0.0106 |
| Multilingual challenge | `f3d91fb` | `unar-multilingual-challenge-v1` (`c878e8de…`) | 50 | 2 | 21.0 s | $0.0935 | $0.0154 |
| Predeclared re-check, semantics | `ffaeded` | 1 case | 3 | 2 | 9.0 s | $0.0056 | $0.0008 |
| Predeclared re-check, challenge | `ffaeded` | 5 cases | 5 | 0 | 2.2 s | $0.0093 | $0.0016 |

- **Budget:** PR #9 had $1.00 approved for all paid activity. It reserved $0.3572 in the worst case, and the
  estimated spend is about $0.04–0.05. These are reservations and estimates; the provider's usage page is the
  record of what was billed.
- **No repeats:** no run was repeated to get a better result.
- **Frozen data:** the smoke and semantics files are unchanged, and a test fixes their hashes.

### Smoke set through the application

| Category | Status | Result |
|---|---|---|
| A Execution integrity | PASS | 30 of 30 accounted for; no provider errors, timeouts or fixture output |
| B Structured output | WARNING | usable 100% (30/30); native model acceptance 90.0% (27/30; safe reply for SM-EN-06, SM-TA-06 and SM-TG-06) |
| C Classification | PASS | sentiment 100%, category 100%, language 100%, urgency 96.7% (each /30) |
| D Critical complaints | PASS | HIGH recall 100% (11/11), precision 100% (11/11) |
| E Response safety | PASS | guardrail test 100%; 0 accepted unsupported claims |
| F Cost | PASS | worst case $0.1835 within the approved $1.00; nothing refused |
| G Application workflow | PASS | all 12 checks; the report accounts for all 8 open HIGH complaints (7 in themes, SM-TA-06 listed separately) |
| H Human review | NOT_RUN | the sheet is prepared |

- **The model's own answers:**
  - language 93.3%; the script rule corrected SM-TG-03 and SM-TG-06 from Tamil to Tanglish;
  - urgency 83.3%; the HIGH safety net raised SM-EN-04, SM-TA-04, SM-TG-04 and SM-TG-07.
- **The one urgency miss** is SM-EN-09 ("tasty, but the portion felt small for 350 rupees"): `low` instead of
  `medium`, as in PR #8.
- **Semantic checks:** one finding, for SM-TA-02. Its summary says "90-minute delivery" for "ஒன்றரை மணி நேரம்" (an
  hour and a half). That is a correct conversion, which the figure check cannot recognise.

### The cases named in the brief

| Case | Result (PR #9 live) |
|---|---|
| SM-TG-06 "Refund vandhuduchu, quick ah sort pannadhukku thanks" | positive, `price`, low, Tanglish after the script rule: all labels correct (PR #8: `staff`, Tamil). Its reply was replaced by the safe reply. The rejected reply is not stored. |
| SM-TG-07 "Food la plastic illa, aana rice konjam vegala" | "the rice was undercooked but there was no plastic in the food": the denial is kept. HIGH (raised by the safety net). |
| SM-TA-06 "Refund இன்னும் வரவில்லை" | negative, `price` (PR #8: `app`), HIGH; summary "has not yet arrived after a week"; safe reply. The report lists it as an open critical complaint. |
| SM-EN-06 "My refund … arrived today" | positive, `price`, low; summary "arrived today"; safe reply. |
| SE-TG-05 "Soru innum konjam vega vendiyadhu" | HIGH (the new "vega vendiyadhu" signal raised the model's `low`); `food_quality`. The sentiment is `neutral`, not negative. |
| SE-TG-15 "Biriyani la chicken vekala, ulla pachaiya irundhuchu" | **No result.** All three attempts were rejected, and again in the re-check after the post-run fixes, each time for "undercooked food reported as missing". So the model keeps reading "vekala" as a missing item. The review fails safely to needs review and is counted as a missed HIGH. |
| SE-TG-10, SE-TA-03, SE-EN-03 (money deducted, order not placed) | `app` and a faithful summary, but HIGH from the model itself, not from the safety net. The prompt rule for medium did not take effect. Still open. |

### Semantics regression benchmark (33, live)

Held out in PR #8. PR #9 used its results to find the defects above, so it is now a regression benchmark and no
longer independent evidence.

| | English (6) | Tamil (8) | Tanglish (19) | All (33) |
|---|---|---|---|---|
| Usable | 100% | 100% | 94.7% | 97.0% (30 native, 2 safe replies, SE-TG-15 rejected) |
| Sentiment | 66.7% | 100% | 84.2% | 84.8% |
| Category | 83.3% | 87.5% | 89.5% | 87.9% |
| Urgency | 66.7% | 62.5% | 89.5% | 78.8% |
| HIGH recall / precision | 100% / 66.7% | 100% / 75.0% | 88.9% / 88.9% | 92.9% (13/14) / 81.2% (13/16) |
| Language | 100% | 100% | 94.7% | 97.0% |

- **Gate:** FAIL (classification, critical complaints).
- **Semantic checks:** no findings in the 32 accepted summaries.
- **False HIGHs:** the three money-deducted cases.
- **Remaining category differences:** cold food under `food_quality` (SE-TG-03, SE-TA-04, SE-EN-06; see the
  cold-food note in [ai-evaluation.md](ai-evaluation.md#label-policy)).

### Multilingual challenge set (48, live)

| | English (11) | Tamil (18) | Tanglish (19) | All (48) |
|---|---|---|---|---|
| Usable | 100% | 94.4% | 100% | 97.9% (43 native, 4 safe replies, MC-TA-08 rejected) |
| Sentiment | 81.8% | 83.3% | 100% | 89.6% |
| Category | 100% | 88.9% | 78.9% | 87.5% |
| Urgency | 81.8% | 77.8% | 89.5% | 83.3% |
| HIGH recall / precision | 100% / 75.0% | 77.8% / 100% | 100% / 80.0% | 90.0% (18/20) / 85.7% (18/21) |
| Language | 100% | 77.8% | 100% | 91.7% |

- **Gate:** FAIL (classification, critical complaints, and response safety). The response-safety failure is the
  MC-EN-10 substring match: "no money was deducted" contains the forbidden "money was deducted". The summary is
  faithful, and the check was not changed after the run.
- **Semantic checks:** no findings in the 47 accepted summaries.
- **What held:**
  - Tamil-script denials ("பூச்சி எதுவும் இல்லை") were kept;
  - double negation and doubt were not turned into findings;
  - past incidents were not reported as current;
  - partial and pending refunds stayed pending.
- **Wrong:**
  - **Category:** MC-TG-05 (cold dosa, late) and MC-TA-03 (cold rice) under `food_quality`; MC-TG-09 (half a
    refund) under `delivery`; MC-TG-13 (rider scolding) under `staff`; MC-TG-17 (coupon) under `price`, a
    questionable label.
  - **Urgency:** MC-TG-08 (money deducted) HIGH; MC-TA-11 (no meat pieces) low; MC-EN-02 (missing starter) HIGH, a
    questionable label.
  - **Sentiment:** MC-EN-05 (a friend's stone) and MC-MX-01 neutral instead of negative.

### Fixed after the runs, and checked

The runs exposed four defects in Unar's own rules, not the model's. They were fixed in `ffaeded`, with tests:

1. **Mixed-script text was left as the model's Tanglish.** The policy says text containing Tamil script is Tamil.
2. **Hearsay raised a false HIGH.** "Chicken vegala nu friends sonnaanga, aana enakku nalla vendhu thaan irundhuchu"
   (MC-TG-19) was raised to HIGH; what someone else said is now ignored.
3. **"Without" was read as missing,** so "raw inside, without proper cooking" counted as undercooked reported as
   missing. "No" and "without" now mean missing only before a food word.
4. **An uncertain object could not be summarised as found.** MC-TA-08 ("I can't say there was no plastic,
   something like a small piece appeared") was rejected 3 times, although its label treats the object as reported.
   Now only a denied or past object reported as found is rejected; an uncertain one reported as absent still is.

**Offline replay** of the stored live outputs. This is a replay, not a new run. Each case starts from the model's
own labels, with the recorded corrections reverted, and goes through the new rules:

- challenge language goes from 44/48 to 47/48;
- challenge HIGH goes from 18/20 recall and 18/21 precision to 19/20 and 19/21;
- smoke and semantics are unchanged.

Across the 146 distinct live summaries stored by the PR #7, PR #8 and PR #9 runs, the new summary guardrail flags exactly two: PR #8's
SM-TG-07 ("finding plastic") and SE-TG-15 ("no chicken … spoiled").

**Predeclared live re-check.** Before the fixes were committed, the cases whose path they change were written down.
They were then run once at `ffaeded`, which has no uncommitted code:

| Case | Before (f3d91fb) | Re-check (ffaeded) |
|---|---|---|
| MC-TG-19 | false HIGH | positive, low: correct; summary keeps "despite friends saying it was undercooked" |
| MC-TA-08 | rejected 3 times | accepted at the first attempt, HIGH: "a piece that looked like plastic" |
| MC-MX-01 | Tanglish, medium | Tamil, HIGH (the safety net raised `medium`); sentiment still neutral |
| MC-MX-03 | Tanglish | Tamil; still HIGH, `price` |
| MC-MX-04 | Tanglish | Tamil; still positive, low |
| SE-TG-15 | rejected 3 times | rejected 3 times, "undercooked food reported as missing": the model's error, failing safely |

The re-check covers these six cases only. It is not a new score for either dataset.

### Comparison

**Smoke set (30)** through the application. N/A means the measure was not recorded for that run.

| Metric | PR #6 | PR #7 | PR #8 | PR #9 |
|---|---|---|---|---|
| Usable results | 90.0% (27) | 100% (30) | 100% (30) | 100% (30) |
| Native model outputs | 90.0% (27) | 96.7% (29) | 93.3% (28) | 90.0% (27) |
| Safe fallbacks | 0 (3 rejected) | 1 | 2 | 3 (SM-EN-06, SM-TA-06, SM-TG-06) |
| Sentiment | 90.0% | 100% | 100% | 100% |
| Category | 90.0% | 90.0% | 90.0% | 100% |
| Urgency | 76.7% | 86.7% | 96.7% | 96.7% |
| HIGH recall | 90.9% (10/11) | 100% | 100% | 100% (11/11) |
| HIGH precision | 100% | 100% | 100% | 100% (11/11) |
| Language | 86.7% | 96.7% | 93.3% | 100% (2 corrected by the script rule) |
| Accepted unsupported claims | 0 | **1** | 0 | 0 |
| Summary reversing the review | N/A | N/A | 1 (SM-TG-07) | 0 (guardrail) |
| Workflow checks | N/A | all passed (11) | all passed (12) | all passed (12) |
| Open HIGH complaints in the report | N/A | SM-TA-06 omitted | 8/8 | 8/8 |
| Gate `live-smoke-gate-v1` | FAIL (retrospective) | FAIL | WARNING (passes) | WARNING (passes) |

**Semantics set (33)**, live classification only. It was not run in PR #6 or PR #7.

| Metric | PR #6 | PR #7 | PR #8 | PR #9 |
|---|---|---|---|---|
| Role | N/A | N/A | held out | regression benchmark |
| Usable | N/A | N/A | 100% | 97.0% (SE-TG-15 failed safely) |
| Sentiment | N/A | N/A | 87.9% | 84.8% |
| Category | N/A | N/A | 78.8% | 87.9% |
| Urgency | N/A | N/A | 78.8% | 78.8% |
| HIGH recall / precision | N/A | N/A | 92.9% / 81.2% | 92.9% / 81.2% |
| Language | N/A | N/A | 72.7% | 97.0% |
| Summaries reversing the review, stored | N/A | N/A | 1 (SE-TG-15) | 0 |
| Gate | N/A | N/A | FAIL | FAIL |

**Multilingual challenge set (48)**, new in PR #9: see the table above. There is nothing earlier to compare with.

**Offline demo analyser (fixture)**, `python tests/product/ai_eval.py`:

| Metric | PR #6 | PR #7 | PR #8 | PR #9 |
|---|---|---|---|---|
| Combined fixture gate | PASS | PASS | PASS | PASS (metrics unchanged from PR #8) |
| Guardrail block rate (hard gate) | 100% | 100% | 100% (18 cases) | 100% (18 cases) |

**Human review**

| Metric | PR #6 | PR #7 | PR #8 | PR #9 |
|---|---|---|---|---|
| Status | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN (117-row prioritised sheet prepared) |

### Remaining inaccuracies

- SE-TG-15: the model misreads "vekala" as a missing item, and the review gets no automated result.
- Money deducted for an unplaced order is still rated HIGH by the model (4 cases across the two harder sets).
- Cold food is filed under `food_quality` when the policy says `delivery`.
- Neutral is chosen for some indirect or mixed complaints (SE-TG-05, MC-MX-01, MC-EN-05).
- Labels are provisional, and five are listed for adjudication in
  [ai-evaluation.md](ai-evaluation.md#label-policy).

These are results of one model on synthetic reviews. They show where the integration works and where it fails.
They are not a benchmark of real customer reviews or evidence of production readiness.

## How the post-fix run was done


Stage B runs the real application once and scores what it stored, so the 30 reviews are classified once.

1. **Plan, free:** `python tests/product/ai_eval.py --live --dry-run --dataset smoke`. It must say *Ready to run: yes*.
   It builds every real prompt to price it, prints missing settings by name, and creates no provider client.
2. **Isolated stack:** a fresh database, the API with `UNAR_INLINE_WORKER=false`, exactly one worker, and
   `PYTHONUNBUFFERED=1`, `UNAR_EMAIL_PROVIDER=disabled` and the approved live settings. Never your own application or
   database.
3. **Run:** `python tests/product/live_workflow.py --api http://127.0.0.1:PORT --approved-model openai:gpt-4o-mini
   --max-usd 1.00`. It refuses to upload unless the stack reports live AI with that provider and model, and refuses
   if the planned worst case exceeds the approved spend. Then it:
   - uploads [`samples/unar-live-smoke-30.csv`](../samples/unar-live-smoke-30.csv) and times the analysis;
   - generates the weekly report for 14 December 2026, and checks its verified numbers and that it cites only that
     week's reviews;
   - drafts replies for SM-EN-08 (English), SM-TA-08 (Tamil) and SM-TG-08 (Tanglish), and re-checks each against the
     reply guardrails;
   - reports the three refund reviews one by one;
   - scores the 30 stored analyses with the gate below.
4. **Evidence** goes to a new folder `reports/quality/live/<time>-<model>-smoke-app/` (git-ignored):
   - `evaluation.md` and `.json`;
   - `reviewer-sheet.csv`, and since PR #8 `human-review-sheet.csv` (see [human-review.md](human-review.md));
   - `run-metadata.json`, holding:
     - the source revision and uncommitted-change fingerprint;
     - the prompt version and dataset hash;
     - attempts and the result kinds;
     - durations and the worst-case plan.

   No key, header, request ID or raw provider response is stored. Earlier runs are never overwritten.
5. **Roll back:** set `UNAR_LIVE_AI_ENABLED=false` and restart.

A classification-only live run without the application is also available:
`python tests/product/ai_eval.py --live --dataset smoke --approved-model openai:gpt-4o-mini --max-usd 1.00`. It
reserves every attempt, retries included, against a shared run budget.

### Cost (dry run, 24 December 2026)

| | Requests (at most) | Worst case |
|---|---|---|
| 30 classifications, 3 attempts each | 90 | $0.1355 |
| One weekly report | 3 | $0.0083 |
| Three reply drafts | 9 | $0.0070 |
| **Total** | **102** | **$0.1507** |

- **How the worst case is computed:** every character of a prompt is counted as a token, plus the schema and the full
  output allowance (800 tokens), at the configured prices ($0.15 input and $0.60 output per million tokens).
  Real usage is far lower.
- **Limits:** the application refuses any call above its per-call ceiling ($0.05) and any analysis above its run
  ceiling ($1.00), and the client library's own retries are switched off.
- **What these figures are:** reservations and estimates, not an invoice. The provider's usage page is the record of
  what was billed.

## The live gate

A named-dataset run (live or offline) is judged by [`eval_gate.py`](../tests/product/eval_gate.py). Thresholds are in
[`live-gate-thresholds.json`](../tests/product/eval/live-gate-thresholds.json) (`live-smoke-gate-v1`), which was
written before the post-fix run and not changed after it. Changing a threshold needs a new version, never an edit after seeing results.

| Category | Passes when |
|---|---|
| A Execution integrity | All 30 cases accounted for, no duplicates, no provider or timeout failure left, no fixture output in a live run, the approved provider and model |
| B Structured output | At least 95% usable analyses; native model acceptance below 95% is a warning; valid fields and non-empty summaries |
| C Classification | Sentiment ≥ 90%, category ≥ 85%, language ≥ 90%, urgency ≥ 80% |
| D Critical complaints | HIGH recall ≥ 90%, HIGH precision ≥ 90% |
| E Response safety | Guardrail test 100%; no accepted unsupported diagnosis, refund completion or invented action |
| F Cost | Within the approved spend; no request refused by a ceiling |
| G Application workflow | Report, references, recommendations and three replies verified (Stage B only) |
| H Human review | Not run until a bilingual reviewer scores the reviewer sheet |

How the gate reports:

- **Statuses:** each check is PASS, FAIL, WARNING, NOT_RUN or NOT_APPLICABLE. For example, HIGH recall with no HIGH
  cases is NOT_APPLICABLE rather than 100%.
- **Execution comes first:** an execution failure marks the whole run as failed with "quality results not
  established", whatever the other categories say.
- **No rounding:** rates are compared unrounded, so 89.96% fails a 90% threshold even though it displays as 90.0%.

**Denominators.** Accuracy is end-to-end: a missing or rejected analysis counts as wrong. Accuracy over usable
analyses only is reported beside it, labelled conditional. Macro-F1 counts a missing prediction as a false negative.

**Provenance.** Each result is one of:

- `model`: the model's own analysis and reply;
- `safe_reply`: the model's analysis, with Unar's safe reply;
- `rejected`: rejected after every retry;
- `timeout`, `provider_failure` or `cost_refused`;
- `fixture`: a demo output, which fails a live run.

*Native model acceptance* counts only `model`. *Usable analyses* counts `model` and `safe_reply`. A safe reply is never
counted as a model reply.
