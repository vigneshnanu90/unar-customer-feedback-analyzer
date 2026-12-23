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
| Live runs | Not executed. They need approved credentials, model and spend. `--live --dry-run` checks readiness and the worst-case cost without sending anything. |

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
  - illness or an allergic reaction after eating;
  - a foreign object;
  - spoiled or raw food;
  - a hygiene failure that affects food;
  - a wrong order that breaks a dietary rule (vegetarian receiving meat);
  - an order not received, or its main item missing;
  - tampered packaging;
  - abuse, threats, discrimination or physical contact;
  - an explicit refund demand, or a threat of legal or regulatory escalation.
- **Medium:**
  - an actionable complaint without safety or escalation, such as delays, billing errors, leaks, app failures and rude but not abusive behaviour;
  - money deducted without a refund demand;
  - a missing side item.
- **Low:** praise, taste preferences, minor inconveniences and suggestions.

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

## Running

```bash
# Windows: backend\.venv\Scripts\python tests\product\ai_eval.py
backend/.venv/bin/python tests/product/ai_eval.py                    # offline, free; exit 1 on a failed gate
backend/.venv/bin/python tests/product/ai_eval.py --write-baseline   # accept the current fixture results
backend/.venv/bin/python tests/product/ai_eval.py --live --dry-run   # live plan: readiness, calls, worst-case cost; sends nothing
backend/.venv/bin/python tests/product/ai_eval.py --live             # PAID: prints the worst-case cost, asks to confirm
```

Outputs in `reports/quality/` (git-ignored):

- `ai-evaluation.md` contains the tables, confusion matrices, missed critical complaints and guardrail results.
- `ai-evaluation.json` contains the machine-readable metrics.
- `human-review.csv` is the reviewer sheet.
- `ai-evaluation-live-dry-run.md` (from `--dry-run`) records whether a live run is configured, the number of calls and
  the worst-case cost. It never prints a key and creates no provider client.

**Live dry run (recorded for PR #5).** 404 reviews (benchmark, challenge and legacy) with up to 3 attempts each. The
worst case is $0.53 without retries and $1.59 if every call retries. Every review fits the per-review ceiling. No
request was sent.

## Human review

Semantic correctness of summaries and replies is **not established** until a bilingual reviewer scores them.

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
- The fact-coverage metric is a keyword proxy, and the claim checks are pattern-based. A determined paraphrase can evade both.
- Disclosure: the fixture's Tamil and Tanglish abuse vocabulary was extended in PR #3 before this dataset was written. Legacy held-out case HO-08 had informed that change, so HO-08 is no longer independent evidence.
- Live-model quality has not been measured. A live run needs approved credentials, model and spend.
