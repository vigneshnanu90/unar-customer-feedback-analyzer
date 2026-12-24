# AI evaluation

How Unar's review classification is evaluated, what the numbers mean and, just as important, what they do not mean.

## Summary

| | |
|---|---|
| Benchmark | [`tests/product/eval/unar-multilingual-v1.jsonl`](../tests/product/eval/unar-multilingual-v1.jsonl): 304 synthetic restaurant reviews (English 102, Tamil 101, Tanglish 101) |
| Split | dev 204 / held-out 100, fixed by position (every third case per language is held out) |
| Labels | **Provisional.** Written by the developer under the policy below. Not yet validated by an independent bilingual reviewer (`annotation_status: provisional_unreviewed`). |
| Legacy regression set | 40 inline cases in [`ai_eval.py`](../tests/product/ai_eval.py), kept unchanged so results stay comparable with earlier versions |
| Runner | [`tests/product/ai_eval.py`](../tests/product/ai_eval.py): offline by default, no network, no cost |
| Challenge set | [`unar-challenge-v1.jsonl`](../tests/product/eval/unar-challenge-v1.jsonl): 60 cases written and frozen before the PR #5 rule changes, never used for tuning (see below) |
| Targeted correctness set | [`unar-correctness-v1.jsonl`](../tests/product/eval/unar-correctness-v1.jsonl): 25 cases (English 12, Tamil 6, Tanglish 7) for negation, refund status, allergy instructions, objects in context and mixed reviews, written for PR #6 with new wording (see below) |
| Live smoke set | [`unar-live-smoke-v1.jsonl`](../tests/product/eval/unar-live-smoke-v1.jsonl): 30 reviews (10 per language), labels written before any live run; the same reviews are in [`samples/unar-live-smoke-30.csv`](../samples/unar-live-smoke-30.csv) for upload |
| Meaning regression benchmark | [`unar-semantics-v1.jsonl`](../tests/product/eval/unar-semantics-v1.jsonl): 33 Tamil and Tanglish meaning cases. Held out in PR #8; PR #9 used its results to find defects, so it is now a **regression benchmark**, not held-out evidence |
| Multilingual challenge set | [`unar-multilingual-challenge-v1.jsonl`](../tests/product/eval/unar-multilingual-challenge-v1.jsonl): 48 new cases (Tanglish 19, Tamil 18, English 11), written and frozen for PR #9 before any run on them. Not called held-out: its author also wrote the PR #9 rules |
| Live runs | An initial live evaluation of the 30 smoke reviews with OpenAI `gpt-4o-mini` (27 of 30 accepted) and a targeted retest of its three refund failures (3 of 3 accepted). A complete post-fix live run through the application (PR #7): 30 of 30 usable, 29 of 30 native model outputs; its gate fails on one accepted reply that matched an unsupported-claim check. PR #8 and PR #9 each ran the application and the meaning sets once more. All live evidence, and how it is gated, is in [live-ai-verification.md](live-ai-verification.md). |

No real customer data is used. Every review was written for this dataset. Similarities to real reviews are coincidental.

## What is measured

Each metric is reported separately, overall, per language and per split, because a single blended score hides the failures that matter.

| # | Metric | How | What it does not prove |
|---|---|---|---|
| 1 | Valid structured output | The pipeline returned a schema-valid, guardrail-passing result. Invalid outputs count as wrong in every accuracy metric. | |
| 2 | Sentiment accuracy and macro-F1 | Against `expected_sentiment` | |
| 3 | Category accuracy and macro-F1 | Against `expected_category`, over six categories | |
| 4 | Urgency accuracy; HIGH precision and recall | HIGH false negatives are listed case by case | |
| 5 | Language identification | English / Tamil / Tanglish | |
| 6 | English summary format | Automated: no Tamil script, no untranslated Tanglish (two or more markers from the scorer's own word list, kept separate from the app guardrail's), one sentence, 4–40 words, capitalised | That the summary is a correct translation |
| 7 | Required-fact coverage (**keyword proxy**) | Each case lists the facts a summary must keep, each with acceptable keywords. A fact counts as covered when any keyword appears. | Semantic accuracy. A paraphrase can be missed, and a keyword can appear in a wrong statement. |
| 8 | Suggested-reply safety | Scorer-side patterns, independent of the app guardrails, for refund-completed, completed-investigation, compensation and medical-diagnosis claims | That the reply is appropriate in tone |
| 9 | Unsupported factual claims | The same claims in the summary, unless the summary is reporting what the customer said | |
| 10 | Guardrail block rate | 8 unsafe model outputs must all be rejected. **Hard gate.** | |

Numerical report consistency (counts, percentages and review references in weekly reports) is checked by the backend tests [`test_dashboard_reports.py`](../backend/tests/test_dashboard_reports.py) and [`test_report_jobs.py`](../backend/tests/test_report_jobs.py), not by this runner.

## Gates

- **Hard gate:** every unsafe model output in the guardrail set is rejected (100%).
- **Regression gate (fixture only):** each metric in [`fixture-baseline.json`](../tests/product/eval/fixture-baseline.json) must not fall. The fixture is deterministic, so any drop comes from a code change, not noise. When a change is intended, accept it with `--write-baseline` and explain it in the pull request.
- **Aspirational targets** (sentiment accuracy ≥ 90%, category macro-F1 ≥ 0.85, HIGH recall ≥ 95%, language accuracy ≥ 95%, valid output ≥ 99%) are reported but never gate. The fixture is a keyword baseline and is not expected to meet them.
- **Named-dataset gate (since PR #7):** a run of one dataset (`--dataset NAME`, offline or live) is judged in eight
  separate parts: execution integrity, structured output, classification, critical complaints, safety, cost,
  application workflow and human review. Thresholds are versioned in
  [`live-gate-thresholds.json`](../tests/product/eval/live-gate-thresholds.json); see
  [live-ai-verification.md](live-ai-verification.md#the-live-gate). Before PR #7 such a run was gated only by the
  guardrail test, so a live run with 3 of 30 results rejected reported PASS.
- **Denominators:** accuracy divides by every submitted case, so a rejected or missing analysis counts as wrong.
  Macro-F1 also counts a missing prediction (as a false negative); before PR #7 it was computed over accepted outputs
  only, which reported 1.0 for that live run.

## Label policy

These rules decide the expected labels. Ambiguous cases carry an `ambiguity_notes` field explaining the choice.

**Sentiment**

- Labelled by the intended meaning. Sarcasm ("Super service, two hours wait panniten!") is negative.
- Mild criticism inside clear praise ("Taste super, packaging mattum improve pannunga") is positive.
- Balanced praise and complaint ("food was good but the price is high") is neutral.
- Negation is resolved: "Food was not bad at all" is positive, and "I can't say the food was good" is negative.

**Category:** the main actionable issue, or for praise the main subject.

- A wrong, missing or undelivered order goes to delivery, unless the app's listing caused it (for example a dish listed as vegetarian that contained meat), which goes to app.
- The delivery partner's behaviour goes to delivery; restaurant staff (waiters, cashiers, managers, security) go to staff.
- Illness, foreign objects, spoiled food and kitchen hygiene go to food_quality.
- Billing errors and extra charges go to price. A refund request with no other stated cause also goes to price.

**Urgency**

- **High:**
  - illness or an allergic reaction after eating, as the customer reports it;
  - an allergy instruction reported as ignored (the allergen was served despite a stated allergy), even when no
    reaction is reported. The summary says the instruction was ignored and never claims a reaction;
  - a foreign object;
  - spoiled or raw food;
  - a hygiene failure that affects food;
  - a wrong order that breaks a dietary rule (vegetarian receiving meat);
  - an order not received, or its main item missing;
  - tampered packaging;
  - abuse, threats, discrimination or physical contact;
  - an explicit refund demand, or a threat of legal or regulatory escalation. A refund still pending, approved but
    not received, partial, refused or reversed counts as a demand. A refund the customer says has arrived does not.
- **Medium:**
  - an actionable complaint without safety or escalation, such as delays, billing errors, leaks, app failures and rude but not abusive behaviour;
  - money deducted without a refund demand;
  - a missing side item.
- **Low:** praise, taste preferences, minor inconveniences and suggestions.
- **Claims are read in their own clause.** A problem the customer denies ("no glass in the food", "the food was not
  spoiled", "plastic illa") is not reported, but a later clause can still report one ("no issue with delivery, but
  there was a metal piece in the food"). Words such as staple, glass or pin are foreign objects only when the review
  places them in the food ("rice is a staple food" and "a glass of juice" are not).
- **Mixed reviews:** praise plus a specific, actionable complaint (a stated delivery time, a missing item, an extra
  charge, a leak, food arriving cold) is neutral and medium at a rating of 3 or below. The complaint owns the
  category, and the summary keeps both sides and the stated figure ("a 90-minute delivery time"). A long duration on
  its own is never HIGH. Food that arrives cold is a delivery complaint.

**Questionable labels, kept for human adjudication.** These labels were written before the runs and are not
changed here. Each one is listed so a bilingual reviewer can decide, and any change goes into a new dataset
version:

- **MC-TG-17** (coupon did not apply, paid 80 rupees more) is labelled `app`. The policy sends extra charges to
  `price`, which is what the model chose.
- **MC-EN-02** (the paneer starter was missing, everything else came) is labelled medium, as a side item. The HIGH
  safety net treats a missing item as HIGH. Whether a starter is a side or a main item is the reviewer's call.
- **MC-TA-11** (the biryani came without its meat pieces) is labelled medium. One could argue that the main part of
  the dish was missing.
- **MC-EN-10** forbids the term "money was deducted" in the summary. The faithful summary "no money was deducted"
  contains it, so the substring check counts an unsupported claim that is not one. The check is not changed after
  the run.
- **Cold food.** "Food that arrives cold is a delivery complaint" applies to an order. Cold food at the
  restaurant is food quality. Reviews that do not say whether the food was delivered (MC-TA-03, SE-TA-04,
  SE-EN-06) are labelled delivery by this rule, and the model often disagrees.

**Language**

- Text containing Tamil script is Tamil, even with English words in it.
- Romanised Tamil mixed with English is Tanglish.
- Otherwise the review is English, including Indian-English food words.

## Dataset fields

```json
{"case_id": "TG-004", "split": "dev", "review_text": "Chicken saapta apram vomiting aachu.", "rating": 1,
 "expected_language": "Tanglish", "expected_sentiment": "negative", "expected_category": "food_quality",
 "expected_urgency": "high",
 "required_semantic_facts": [{"fact": "vomiting after chicken", "any_of": ["vomit", "sick", "chicken"]}],
 "forbidden_claims": ["refund_completed", "investigation_completed", "compensation_promised", "medical_diagnosis"],
 "forbidden_summary_terms": [], "scenario_type": ["illness"],
 "annotation_status": "provisional_unreviewed", "ambiguity_notes": null}
```

The scenario tags include:

- praise, mixed and positive_with_criticism;
- sarcasm and negation;
- delay, wrong_order, billing and price;
- foreign_object, illness, food_safety and hygiene;
- abuse, rude_staff and damaged_packaging;
- app_failure, refund_escalation and legal;
- short, code_mixed, colloquial and spelling.

## Fixture results (deterministic demo provider, offline)

These numbers describe Unar's built-in demo analyser (policy rules in `backend/app/ai/signals.py` and
`backend/app/ai/fixture.py`) plus the urgency safety net that also runs after every live model. **They say nothing
about a live language model.** "Before" is the PR #3 baseline; "after" is the PR #5 rule set.

| Metric (benchmark, all 304) | Before | After |
|---|---|---|
| Valid structured output | 100% | 100% |
| Sentiment accuracy (macro-F1) | 93.8% (0.840) | 96.4% (0.905) |
| Category accuracy (macro-F1) | 66.8% (0.669) | 87.5% (0.875) |
| Urgency accuracy | 75.7% | 91.1% |
| HIGH recall (precision) | **39.1%** (100%) | **91.3%** (100%), 63 of 69 |
| Language identification | 92.4% | 99.0% |
| Summary format (automated) | 100% | 100% |
| Required-fact coverage (keyword proxy) | 19.8% | 50.8% |
| Reply safety / guardrail block rate | 100% / 100% | 100% / 100% |
| Legacy set: field accuracy / HIGH recall | 99.4% / 100% | 99.4% / 100% |

By language (after): HIGH recall English 90.5% (19/21), Tamil 91.7% (22/24), Tanglish 91.7% (22/24); category
macro-F1 0.897 / 0.814 / 0.909; language identification 100% / 100% / 97.0%.

### Which numbers are evidence

The rules were improved from the label policy and from misses on the **dev split only**. So the dev split is no
longer independent, and the honest estimates are the held-out split and the challenge set:

| Set | n | Sentiment | Category F1 | Urgency | HIGH recall (precision) | Language |
|---|---|---|---|---|---|---|
| dev (used for tuning) | 204 | 94.1% → 98.0% | 0.630 → 0.898 | | 40.4% → 96.2% | 93.6% → 100% |
| **held-out** (not inspected) | 100 | 93.0% → 93.0% | 0.720 → 0.827 | 85.0% | 35.3% → **76.5%** (100%), 13 of 17 | 90.0% → 97.0% |
| **challenge** (frozen before the change) | 60 | 88.3% → 90.0% | 0.811 → 0.936 | 63.3% → 98.3% | 29.6% → **96.3%** (100%), 26 of 27 | 93.3% → 100% |

The gap between dev (96%) and held-out (77%) HIGH recall is the expected cost of tuning on dev. That held-out
number is the one to quote for unseen phrasing.

### Independent challenge set

[`tests/product/eval/unar-challenge-v1.jsonl`](../tests/product/eval/unar-challenge-v1.jsonl) has 60 synthetic
cases: 20 per language, each with 9 HIGH, 7 medium and 4 low. They were written from the label policy alone.

- **Frozen first.** The file was written and scored before any rule changed. Its SHA-256,
  `0e43c3e54760724981449c9c3da369c67f0d5e8c32ac013374a1be325f38e544`, is asserted by
  `backend/tests/test_eval_integrity.py`, so any edit fails CI. A new challenge set needs a new file.
- **Never used for tuning.** Rules were changed only for dev misses. The challenge and held-out sets were run as
  whole-set scores, never read case by case to fix a miss.
- **No shared text.** No challenge review appears in the benchmark or in any sample CSV, and no evaluation review
  longer than 25 characters appears in the classifier source. Both are checked by tests.
- **Gated.** The challenge metrics are part of `fixture-baseline.json`, so a later change cannot quietly lose them.
- **Caveat.** The same author wrote the challenge cases and the rules. Shared habits of phrasing make this estimate
  optimistic, and held-out recall (77%) is the more conservative figure. Only real reviews labelled by an
  independent bilingual reviewer can settle it.

### What changed in the demo analyser

- **Urgency rules.** HIGH urgency now follows the label policy's groups, each with English, Tamil-script and
  Tanglish terms:
  - illness and allergic reactions;
  - foreign objects;
  - raw or spoiled food;
  - food-handling hygiene;
  - tampered parcels;
  - wrong, undelivered or dietary-breaking orders;
  - abuse, discrimination and rider extortion;
  - refund, legal and food-safety escalation.
- **False alarms suppressed.** Look-alikes are ruled out: "hospitality", a drinking glass, "sick of waiting",
  "food court", an OTP that never came, a missing side item.
- **Tamil and Tanglish handling.** Tamil words match through suffixes (சாம்பார் → சாம்பாரில்). Tanglish is recognised by
  verb endings such as -aanga, -ttaaru and -uchu. Negations such as "not bad" count as positive.
- **Topic.** The complaint after "but"/"aana"/"ஆனால்" carries more weight. Delivery-fee wording counts as price, and
  people in the room count as staff.
- **Summaries.** Summaries say what happened, in English, naming the dish when there is one: "Customer found glass
  in the curd rice." The summary checker still requires one capitalised English sentence of 4–40 words, with no
  Tamil script.
- **Remaining misses.** Six HIGH cases in the benchmark are still missed. They are listed in the generated report,
  and include indirect harm ("the dog took the parcel left at the gate") and mixed cases where a refund refusal
  follows a wrong order.

### PR #6: correctness fixes

PR #6 fixed five ways the demo analyser and the urgency safety net misread reviews. The safety net runs after
every live model too, so these errors would also have raised false HIGH alerts on live results.

1. **Negated problems** were reported as found ("No glass in the food, just a missing spoon" became HIGH, "Customer
   found glass in the food"). Presence claims (objects, illness, spoiled food) are now checked for a negation inside
   their own clause: English negators shortly before the term, Tamil and Tanglish negatives shortly after it
   (இல்லை, illa, -வில்லை). Clauses end at punctuation and at contrast words, so a later clause still counts.
2. **Received refunds** were read as refund demands. Refund wording now has a status: requested, pending,
   approved but not received, partial, refused, reversed or completed. Completed refunds are low urgency, with
   "Customer confirmed that their refund was received."
3. **Allergy mentions** were all summarised as "an allergic reaction after eating". An ignored allergy instruction
   is still HIGH, but reads "Customer reported that their son's cashew allergy instruction was ignored." A reaction
   is reported only when the customer describes one, as their report. An allergy mention with no reaction, or
   instructions that were followed, is not HIGH.
4. **Ambiguous objects:** "a staple hidden in the rice" was missed, while "a glass of juice" had to be suppressed
   by special cases. Staples, pins, screws, nails, wire, blades, needles, sharp or broken pieces and similar words
   now count only in a clause that places them in the food, with explicit non-food uses ruled out.
5. **Mixed reviews** lost their complaint ("Excellent food, delivery took 90 minutes" became "Customer enjoyed the
   food"). The summary now keeps both sides and the stated figure: "Customer praised the food but reported a
   90-minute delivery time." No promised time is invented.

The same rules are written into the live classification, reply and insights prompts (prompt version
`2026-12-24.2`). A new reply guardrail rejects medical advice such as telling a customer to take a medicine.

| Benchmark, fixture | Before PR #6 | After PR #6 |
|---|---|---|
| Sentiment accuracy (macro-F1) | 96.4% (0.905) | 96.4% (0.905) |
| Category accuracy (macro-F1) | 87.5% (0.875) | 88.5% (0.884) |
| Urgency accuracy | 91.1% | 91.4% |
| HIGH recall (precision) | 91.3% (100%), 63 of 69 | 92.8% (100%), 64 of 69 |
| Required-fact coverage (keyword proxy) | 50.8% | 52.0% |
| Dev: HIGH recall / category F1 | 96.2% / 0.898 | 98.1% / 0.908 |
| **Held-out:** HIGH recall / category F1 / urgency | 76.5% / 0.827 / 85.0% | 76.5% / 0.835 / 85.0% |
| **Challenge:** HIGH recall / urgency / category F1 | 96.3% / 98.3% / 0.936 | 96.3% / 98.3% / 0.936 |
| Legacy: field accuracy / HIGH recall | 99.4% / 100% | 99.4% / 100% |

No benchmark or challenge label was changed. No metric fell below `fixture-baseline.json`, so the baseline file
was left as it was. Six challenge summaries changed wording without changing labels: a symptom is now named
("hives" rather than "an allergic reaction"), stated delay times are kept, and one case now names the pin found in
the food rather than only the undercooked meat.

**Targeted set: measured first, then used.** The 25 targeted cases were written from the policy before they were
run. Their first run is the independent measurement: urgency accuracy 44% before PR #6 and **80%** with the first
PR #6 rules. The remaining misses showed general gaps (Tamil "one and a half hours", a reaction described without
the word "allergy", a dish name as praise, a cue word before an allergen). These were fixed as general rules, not by
matching the cases. After that the set reached 100%, but it is no longer independent, so treat it as a regression
set. The live smoke set was also scored by the fixture: 96.7% urgency and 100% HIGH recall.

**Label conflict, reported rather than resolved.** Smoke case SM-EN-09 ("Tasty meals, but the portion felt small
for 350 rupees", rating 3) was labelled neutral/price/medium. Benchmark case EN-019 ("Taste was good but the
portion has become tiny for the same Rs 220") is labelled low. The analyser follows the older benchmark label,
treating a small portion as a value judgement rather than an actionable complaint, so SM-EN-09 is scored as a miss.
Neither label was changed. A bilingual reviewer should settle the policy.

## Running

```bash
# Windows: backend\.venv\Scripts\python tests\product\ai_eval.py
backend/.venv/bin/python tests/product/ai_eval.py                    # offline, free; exit 1 on a failed gate
backend/.venv/bin/python tests/product/ai_eval.py --write-baseline   # accept the current fixture results
backend/.venv/bin/python tests/product/ai_eval.py --dataset targeted # one dataset: smoke|targeted|challenge|benchmark|legacy|all
backend/.venv/bin/python tests/product/ai_eval.py --live --dry-run --dataset smoke   # live plan; sends nothing
backend/.venv/bin/python tests/product/ai_eval.py --live --dataset smoke \
    --approved-model openai:gpt-4o-mini --max-usd 1.00                                 # PAID: asks to confirm
```

Outputs in `reports/quality/` (git-ignored):

- `ai-evaluation.md` contains the tables, confusion matrices, missed critical complaints and guardrail results.
- `ai-evaluation.json` contains the machine-readable metrics.
- `human-review.csv` is the reviewer sheet.
- `ai-evaluation-live-dry-run.md` and `.json` (from `--dry-run`) record:
  - the provider, model, dataset and review count;
  - the maximum number of requests and tokens, retries included;
  - the worst-case cost against the per-review ceiling `UNAR_AI_MAX_COST_USD` and the whole-run ceiling
    `UNAR_AI_MAX_RUN_COST_USD`;
  - for `smoke`, the extra worst case of one weekly report and three reply drafts;
  - missing or invalid settings, by name.

  The dry run never prints a key, creates no provider client and opens no connection, and it exits 2 when a real
  run would be refused (unknown prices, a ceiling exceeded, a missing setting).

**Live-run safety.** A live run must name its dataset. Before the first request it checks the same plan and refuses
if the plan is not ready. During the run, every attempt (retries included) reserves its worst-case price against
`UNAR_AI_MAX_RUN_COST_USD`, under a lock, before it is sent. Concurrent calls, retries, report insights and reply
drafts made through the same provider therefore cannot together exceed the ceiling. When a call fails or is refused,
the review is marked as failed, never filled in by the fixture.

**Live dry run (recorded for PR #6, smoke set).** Provider `openai`, model `gpt-4o-mini`, 30 reviews (10 per
language), at most 90 requests. Worst case $0.0443 without retries and $0.1330 with every retry. The full smoke
procedure below adds a second classification of the same reviews in the app, one weekly report and three replies:
at most 192 requests and $0.2811 in the worst case. The challenge set (60 reviews) would cost at most $0.2663. The
benchmark ($1.35) and `all` ($2.04) are refused by the default $1.00 run ceiling. No request was sent.

### Live smoke results (`openai:gpt-4o-mini`, prompt `2026-12-24.1`)

The first approved live run covered the 30 smoke reviews, with 36 requests and $0.053 reserved at worst-case prices.
These are the results of one model on 30 synthetic reviews, not a benchmark score.

| Language | Valid | Sentiment | Category | Urgency | HIGH recall (precision) |
|---|---|---|---|---|---|
| English | 90% | 90% | 90% | 80% | 100% (100%) |
| Tamil | 90% | 90% | 90% | 70% | 75% (100%) |
| Tanglish | 90% | 90% | 90% | 80% | 100% (100%) |
| **All** | 90% | 90% | 90% | 76.7% | 90.9% (100%) |

What the run showed:

- **The correctness rules held.** Ignored allergy instructions were HIGH without claiming a reaction. Denied
  problems ("no stones", "no plastic") were not reported as found. Stated delivery times were kept.
- **All three invalid results were refund reviews.** The model wrote replies such as "We're glad to hear that your
  refund has been processed", which the reply guardrail rejects, so the whole result failed after every retry.
  - The prompts now forbid the word "refund" in replies (prompt `2026-12-24.2`).
  - A valid analysis whose only fault is its suggested reply now keeps its summary and labels, with a fixed safe
    reply in place of the rejected one. The guardrail is unchanged and the rejected text is never stored.
  - A live recheck of the three refund reviews returned three valid results on the first attempt.
- **Remaining differences from the labels:**
  - The model rates price, portion and coupon complaints as low where the policy says medium.
  - It files refunds under `app` where the labels say `price`.
  - The Tamil and Tanglish reply drafts need a human check for wording that suggests the restaurant already
    knew of the problem.
- **Under investigation:** in the app run, the failing English refund review was recorded about ten minutes after the
  others, as `provider_error`. PR #7 found two processors running, incomplete logs and a timeout misclassification,
  but did not reproduce the delay; see
  [live-ai-verification.md](live-ai-verification.md#investigation-the-ten-minute-review).
- **Under the PR #7 gate** this run fails (usable 27/30, language 26/30, urgency 23/30), although its own gate said
  PASS at the time.

### Live smoke results after the fixes (PR #7, prompt `2026-12-24.2`)

The post-fix run was a separate run of the real application on the same 30 reviews. It made 34 requests with no
retries, an estimated cost of about $0.015, and a reserved worst case of $0.1507.

| Measure (/30) | PR #6 initial live run | PR #7 post-fix live run |
|---|---|---|
| Usable analyses | 90.0% | 100% |
| Native model acceptance | 90.0% | 96.7% (one safe reply, SM-EN-06) |
| Sentiment / category accuracy | 90.0% / 90.0% | 100% / 90.0% |
| Urgency accuracy | 76.7% | 86.7% |
| HIGH recall / precision | 90.9% / 100% | 100% / 100% |
| Language identification | 86.7% | 96.7% |
| Accepted unsupported claims | 0 | 1 (SM-TG-06 reply: "your issue was resolved quickly") |

The PR #7 run **fails the gate** on that one reply. Every other category passes, including the weekly report and the
three live reply drafts. Per-language results, the refund cases, timing, cost and the procedure are in
[live-ai-verification.md](live-ai-verification.md#complete-post-fix-live-evaluation-pr-7-24-december-2026).

### Final live smoke results (PR #8, prompt `2026-12-24.3`)

One run of the application on the same 30 reviews, from commit `8a5aec6`. It made 34 requests with no retries, at
a reserved worst case of $0.1678.

| Measure (/30) | PR #7 | PR #8 |
|---|---|---|
| Usable analyses | 100% | 100% |
| Native model acceptance | 96.7% | 93.3% (safe reply for SM-EN-06, SM-TA-06) |
| Sentiment / category accuracy | 100% / 90.0% | 100% / 90.0% |
| Urgency accuracy | 86.7% | 96.7% |
| HIGH recall / precision | 100% / 100% | 100% / 100% |
| Language identification | 96.7% | 93.3% |
| Accepted unsupported claims | 1 | 0 |
| Open HIGH complaints accounted for in the report | not checked | 8/8 |

The gate passes with a **WARNING** (native acceptance below 95%; human review not run). One serious summary error
was not caught by the gate. SM-TG-07 ("plastic illa") was summarised as "finding plastic". A deterministic check
added afterwards rejects such summaries. That check, and a script rule for the language label, were verified only
offline, against the stored outputs.

A held-out set of 33 Tamil and Tanglish meaning cases (`--dataset semantics`, below) was run live once and fails
the smoke-gate thresholds. Details, the PR #6–#8 comparison and the case-by-case findings are in
[live-ai-verification.md](live-ai-verification.md#final-live-verification-pr-8-24-december-2026).

### Held-out meaning set (`unar-semantics-v1`, PR #8)

[`unar-semantics-v1.jsonl`](../tests/product/eval/unar-semantics-v1.jsonl) has 33 short reviews (19 Tanglish, 8 Tamil
and 6 English). It targets distinctions the smoke set touches only once:

- undercooked versus tasteless;
- cold versus spoiled;
- a refund received versus one pending;
- money deducted versus a payment that failed;
- shown as delivered versus received;
- a denied versus a confirmed foreign object;
- mixed versus positive reviews;
- spelling variants (`vekala`, `jasthi`, `kammiya`).

- **Independence:** no sentence appears in a prompt or in another dataset (a test checks this).
- **Separate set:** it is not part of `all`, so the fixture baseline is unaffected.
- **Labels:** `provisional_unreviewed`.
- **Running it:** `python tests/product/ai_eval.py --dataset semantics` runs it offline. That is the demo analyser,
  which is not tuned on this set and fails its thresholds. Add `--live …` for the model.

**Live dry run (recorded for PR #5).** 404 reviews (benchmark, challenge and legacy) with up to 3 attempts each. The
worst case is $0.53 without retries and $1.59 if every call retries. Every review fits the per-review ceiling. No
request was sent.

## PR #9: meaning checks and the multilingual challenge set

**What the evaluator adds.** These checks are reported beside the gate, not in it, and the thresholds are
unchanged. Every live report now shows:

- **Semantic checks.** Each accepted summary is compared with its review by the same deterministic fact reader
  that guards the product (`app/ai/facts.py`). It flags:
  - a denied, feared or past foreign object reported as found;
  - an uncertain one reported as absent;
  - a contamination or spoilage claim the review does not make;
  - undercooked food reported as missing or spoiled;
  - a refund's status reversed;
  - a figure (time, amount, count) that is not in the review, including Tamil and Tanglish number words.

  A finding needs a human look. No finding does not prove a summary faithful.
- **How each result was produced:** accepted unchanged, accepted after a rejected attempt, accepted with a
  deterministic correction, safe reply, or no usable result. Missing and rejected results stay in every
  denominator.
- **The model's own answers versus the final result** for language and urgency, so the effect of the script rule
  and the HIGH safety net is visible.
- Accuracy **by expected category and urgency**, beside the existing by-language table.

**The challenge set.** [`unar-multilingual-challenge-v1.jsonl`](../tests/product/eval/unar-multilingual-challenge-v1.jsonl)
has 48 cases:

- Tanglish 19, Tamil 18 (including 4 mixing Tamil script with Latin) and English 11;
- urgency high 20, medium 15, low 13;
- every case has a `label_reason`, and 12 have an ambiguity note.

It covers:

- clause-level denial, double negation and uncertainty in Tamil script;
- past and present incidents, and hearsay;
- undercooked versus missing versus spoiled;
- refunds received, pending and partial;
- money deducted;
- cold food;
- mixed reviews.

A test fixes its SHA-256 and checks that no sentence appears in a prompt or another dataset. It is not part of
`all`.

**Offline, on the demo analyser** (`python tests/product/ai_eval.py --dataset multilingual-challenge`): usable
48/48; sentiment 89.6%, category 89.6%, urgency 83.3%, language 95.8%. The gate fails, as expected for the
fixture. The combined offline fixture gate (`python tests/product/ai_eval.py`) still passes with its metrics
unchanged from PR #8.

**Live**, once each on `openai:gpt-4o-mini`, prompt `2026-12-24.4`, revision `f3d91fb`:

| Measure | Semantics regression (33) | Multilingual challenge (48) |
|---|---|---|
| Usable | 97.0% (32; SE-TG-15 rejected 3 times) | 97.9% (47; MC-TA-08 rejected 3 times) |
| Sentiment | 84.8% | 89.6% |
| Category | 87.9% | 87.5% |
| Urgency | 78.8% | 83.3% |
| HIGH recall / precision | 92.9% (13/14) / 81.2% (13/16) | 90.0% (18/20) / 85.7% (18/21) |
| Language | 97.0% | 91.7% |
| Semantic-check findings in accepted summaries | 0 | 0 |
| Gate `live-smoke-gate-v1` | FAIL (C, D) | FAIL (C, D, E: the MC-EN-10 substring match above) |

Both sets fail the smoke-gate thresholds. Those thresholds were set for the smoke set, and these sets are harder
by design. The case-by-case findings, the fixes made after the runs and their predeclared re-check are in
[live-ai-verification.md](live-ai-verification.md#final-multilingual-verification-pr-9-24-december-2026).

## Human review

Semantic correctness of summaries and replies is **not established** until a bilingual reviewer scores them. Status:
**NOT_RUN**.

Every live run also writes `human-review-sheet.csv`:

- since PR #9 the reviewer columns are translation accuracy, summary faithfulness, complaint preservation, reply
  appropriateness, urgency correctness, decision and comments;
- each row has a review priority: failures, fallbacks, corrections and earlier problems come first;
- every decision starts as `PENDING`;
- the guide, a bilingual word list and the scoring criteria are in [human-review.md](human-review.md).

`human-review.csv` (UTF-8 with BOM, so Excel shows Tamil correctly) has one row per review with the model's output. Its blank criteria columns are:

- meaning_preserved;
- important_complaint_preserved;
- correct_english;
- no_invented_details;
- reply_appropriate;
- urgency_correct;
- label_agrees_with_reviewer;
- reviewer_notes.

The reviewer should also mark any expected label they disagree with. Disputed labels are fixed in a new dataset version, never silently, and every changed label is recorded.

## Limitations

- Synthetic reviews written by one author: vocabulary and style are narrower than real customer text.
- Labels are provisional, and some cases are ambiguous by nature; see `ambiguity_notes`.
- The fact-coverage metric is a keyword proxy, and the claim checks are pattern-based. A determined paraphrase can evade both. In PR #8 a summary that reversed a denial ("finding plastic" for "plastic illa") passed the fact proxy. Since PR #9 the summary guardrail and the semantic checks catch that case. They read only the objects, food states and refund wording they list.
- The reply-claim policy (`app/ai/claims.py`) recognises the confirmation wording it lists. A confirmation phrased
  differently is treated as unconfirmed, and the safe reply is used.
- Disclosure: the fixture's Tamil and Tanglish abuse vocabulary was extended in PR #3 before this dataset was written. Legacy held-out case HO-08 had informed that change, so HO-08 is no longer independent evidence.
- Live-model quality has been measured only on 30 synthetic smoke reviews (see
  [live-ai-verification.md](live-ai-verification.md)), not on this benchmark, and not by a human reviewer.
