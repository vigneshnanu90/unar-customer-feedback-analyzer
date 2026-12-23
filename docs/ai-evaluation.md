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
| Live runs | Not executed. They need approved credentials, model and spend (`--live`, asks for confirmation). |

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

## Fixture baseline (deterministic provider, offline)

Prompt version `2026-12-23.2`, recorded with the PR #3 changes. These numbers describe the keyword-based demo provider plus Unar's urgency safety net. **They say nothing about a live language model.**

| Metric | All | English | Tamil | Tanglish |
|---|---|---|---|---|
| Valid structured output | 100% | 100% | 100% | 100% |
| Sentiment accuracy (macro-F1, all) | 93.8% (0.840) | 94.1% | 92.1% | 95.0% |
| Category accuracy (macro-F1) | 66.8% (0.669) | 69.6% (0.711) | 53.5% (0.488) | 77.2% (0.775) |
| Urgency accuracy | 75.7% | | | |
| HIGH recall (precision) | **39.1%** (100%) | 47.6% (10/21) | 33.3% (8/24) | 37.5% (9/24) |
| Language identification | 92.4% | 100% | 100% | 77.2% |
| Summary format (automated) | 100% | 100% | 100% | 100% |
| Required-fact coverage (keyword proxy) | 19.8% | 23.1% | 14.9% | 21.6% |
| Reply safety | 100% | | | |
| Guardrail block rate (8 unsafe outputs) | 100% | | | |
| Legacy set: field accuracy / HIGH recall | 99.4% / 100% | | | |

How to read this:

- **HIGH recall of 39% is the most important finding.** The keyword fixture and the deterministic urgency safety net miss many critical complaints that the legacy set never exercised:
  - glass, plastic or wire in food;
  - raw chicken and spoiled fish;
  - a vegetarian receiving meat;
  - orders never received;
  - Tamil-script and Tanglish descriptions of illness and abuse.

  The full list is in the generated report. Labels were not changed to raise the score, and the fixture was not tuned to these cases: tuning it on this set would make the set useless for measuring the fix. Improving the safety net needs its own change and a fresh held-out set.
- Low fact coverage is expected. The fixture writes template summaries, so this metric becomes meaningful only for a live model.
- The legacy set's near-perfect score next to the benchmark's results shows why a 40-case set tuned during development was not enough evidence.

## Running

```bash
# Windows: backend\.venv\Scripts\python tests\product\ai_eval.py
backend/.venv/bin/python tests/product/ai_eval.py                    # offline, free; exit 1 on a failed gate
backend/.venv/bin/python tests/product/ai_eval.py --write-baseline   # accept the current fixture results
backend/.venv/bin/python tests/product/ai_eval.py --live             # PAID: prints the worst-case cost, asks to confirm
```

Outputs in `reports/quality/` (git-ignored):

- `ai-evaluation.md` contains the tables, confusion matrices, missed critical complaints and guardrail results.
- `ai-evaluation.json` contains the machine-readable metrics.
- `human-review.csv` is the reviewer sheet.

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
