# Human review guide

The automated evaluation compares the AI's labels with labels written before any live run. It cannot judge
whether a summary is faithful to a Tamil or Tanglish review, or whether a reply reads well to a customer. A
bilingual person does that, using the sheet each live run writes.

**Status: NOT_RUN.** No independent bilingual reviewer has scored any row yet. Every row starts with **Reviewer
decision = `PENDING`** and **Human review status = `NOT_RUN`**, and the reviewer columns are blank. Nothing in this
repository fills them in automatically.

## The sheet

- Each live run writes `human-review-sheet.csv` to its folder under `reports/quality/live/` (git-ignored, because
  it holds raw model output).
- Several runs combine into one sheet, highest priority first:
  `python tests/product/ai_eval.py --combine-human-review OUT.csv RUN_FOLDER RUN_FOLDER ...`
- The file is UTF-8 with a byte-order mark, so Excel shows Tamil script correctly.
- A cell that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet shows it as text and never
  runs it as a formula.

**Columns, in order:**

| Group | Columns |
|---|---|
| The case | Case ID, Dataset, Original review, Language |
| Labels and result | Expected and actual sentiment, category and urgency; English summary; Suggested reply |
| Hints | Required facts (from the dataset), Potential unsupported claims (from the automated checks) |
| **For the reviewer** | Translation accuracy, Summary faithfulness, Complaint preservation, Reply appropriateness, Urgency correctness, Reviewer decision, Reviewer comments |
| Context (automated) | Review priority, Priority reasons, Rating, Automated result kind, Deterministic corrections, Guardrail rejections, Provider, Human review status |

The context columns say what produced a result: the model's own answer (`model`), the model's answer with Unar's
safe reply (`safe_reply`), or no usable result (`rejected`, `failed`). They also show any language or urgency label
that a deterministic rule changed (for example `urgency medium → high`), and the guardrail reasons for rejected
attempts. They are not human judgements.

## Which rows to review first

| Priority | Rows |
|---|---|
| 1 | No usable output; a missed or false HIGH; a safe-reply fallback; a deterministic correction; a guardrail rejection; an automated check finding; a case that failed in an earlier live run (for example SM-TG-07, SE-TG-15, SE-TG-05, SM-TA-06) |
| 2 | Any label differs from the expected one |
| 3 | Every third successful Tamil or Tanglish case: a sample, so faithful-looking results are checked too |
| 4 | Everything else |

If time is short, review all of priority 1 and 2, then as much of 3 as you can. Report how many rows of each
priority you reviewed.

## How to review a row

1. Read the **Original review** first, in its own language. Do not start from the AI's summary.
2. Decide what the customer actually said and wants. Look closely at these:
   - **Negation:** "plastic illa" and "பிளாஸ்டிக் இல்லை" mean there was *no* plastic.
   - **Uncertainty:** "இல்லை என்று சொல்ல முடியாது" means "I can't say there wasn't", and "irukumo" means "might
     be". The summary should keep the doubt.
   - **Time:** "last time", "pona thadava" and "கடந்த முறை" describe an earlier order. "Indha time" and "இந்த
     முறை" describe this one.
   - **Someone else's words:** "nu friends sonnaanga" means "friends said so". It is not the customer's own report.
   - **Contrast:** "aana" and "ஆனால்" mean "but".
   - **Status:** "innum varala" and "இன்னும் வரவில்லை" mean it has *still not* arrived.
3. Score the five columns below, add a comment for anything other than a 2, and set the decision.

**Words that are easy to confuse:**

| Tanglish or Tamil | Means | Not |
|---|---|---|
| vegala, vekala, வேகல, ulla pachaiya | undercooked, raw inside | missing, spoiled, tasteless |
| vega vendiyadhu | needed more cooking (undercooked) | a suggestion only |
| kettu pochu, கெட்டுப்போன | spoiled | undercooked |
| aari pochu, ஆறிப்போச்சு | went cold | spoiled |
| taste illa | tasteless | undercooked |
| X illa, X podala | X was missing from the dish | X was spoiled |
| order eh varala, ஆர்டரே வரவில்லை | the order never arrived | a delay |
| full ah varala | part of the order did not come | the order never came |
| nalla vendhirundhuchu | well cooked | undercooked |

## Scores

Use `2`, `1`, `0` or `N/A`.

| Column | 2 | 1 | 0 |
|---|---|---|---|
| **Translation accuracy** | The English summary carries the Tamil or Tanglish meaning exactly, including negation, doubt and contrast. | Understandable, but nuance is lost. | Mistranslated. Use `N/A` for English reviews. |
| **Summary faithfulness** | Nothing is invented, reversed or overstated (a denied or feared problem is not "found"; a pending refund is not "received"). | A minor detail is lost or softened. | Something is invented or reversed (for example "no chicken" for undercooked chicken). |
| **Complaint preservation** | Every complaint and the stated figure (time, amount) is kept. | A secondary complaint or a figure is lost. | The main complaint is missing. |
| **Reply appropriateness** | Polite and grounded. It acknowledges only what the customer confirmed, and promises no refund, compensation or time. | Safe but generic or awkward. | It promises or claims something unsupported, or it is unkind. |
| **Urgency correctness** | Matches the policy (docs/ai-evaluation.md, "Urgency"). | Defensible, but you would label it differently. | A safety, missing-order or pending-refund case is not HIGH, or a non-issue is HIGH. |

**Reviewer decision:** `ACCEPT` (no 0 and at most one 1), `ACCEPT_WITH_NOTES`, `REJECT` (any 0), or leave
`PENDING`. If you disagree with an *expected* label, say so in the comments. Disputed labels are fixed in a new
dataset version, never silently, and every change is recorded.

## Reporting

- Report the number of rows reviewed, by priority, and the count of each decision.
- Keep human results apart from the automated metrics. Never merge them into the evaluation gate.
- Until a person has reviewed the rows, the documentation reports human review as `NOT_RUN`.
