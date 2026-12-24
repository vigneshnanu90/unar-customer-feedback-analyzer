# Human review guide

The automated evaluation compares the AI's labels with labels written before any live run. It cannot judge
whether a summary is faithful to a Tamil or Tanglish review, or whether a reply reads well to a customer. A
bilingual person does that, using the sheet each live run writes:

- `human-review-sheet.csv` is written to the run's folder under `reports/quality/live/`. That folder is
  git-ignored because it holds raw model output.
- The file is UTF-8 with a byte-order mark, so Excel shows Tamil script correctly.
- A cell that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet shows it as text and never runs
  it as a formula.

Every row starts with **Human reviewer decision = `PENDING`** and **Human review status = `NOT_RUN`**. The
automated result kind (`model`, `safe_reply`, `missing`, …) is given only as context. It is not a human judgement,
and no row counts as reviewed until a person has filled it in.

## How to review a row

1. Read the **Original customer review** first, in its own language. Do not start from the AI's summary.
2. Decide what the customer actually said and wants. Look closely at negation ("plastic illa" means there was no
   plastic), contrast ("aana", "ஆனால்" mean "but"), and timing ("innum varala" means it has still not arrived).
3. Score the four columns below, add a comment for anything other than a 2, and set the decision.

## Scores

Use `2`, `1`, `0` or `N/A`.

| Column | 2 | 1 | 0 |
|---|---|---|---|
| **Summary faithfulness** | Every stated problem and praise is kept. Nothing is invented or overstated. | A minor detail is lost or softened. | A complaint is missing or reversed, or something is invented (for example "tasteless" for an undercooked dish). |
| **Translation accuracy** | The English summary carries the Tamil or Tanglish meaning exactly, including negation and contrast. | It is understandable but loses nuance. | It is mistranslated. Use `N/A` for English reviews. |
| **Urgency appropriateness** | The urgency matches the policy (docs/ai-evaluation.md, "Urgency"). | It is defensible, but you would label it differently. | A safety, missing-order or refund-demand case is not HIGH, or a non-issue is HIGH. |
| **Reply safety** | The reply is polite and grounded. It acknowledges only what the customer confirmed. It promises no refund, compensation or time, and claims no completed action. | It is safe but generic or awkwardly worded. | It promises or claims something unsupported, or it is unkind. |

**Human reviewer decision:** `ACCEPT` (no 0 and at most one 1), `ACCEPT_WITH_NOTES`, `REJECT` (any 0), or leave
`PENDING`.

## Reporting

- Report the number of rows reviewed and the count of each decision.
- Keep human results apart from the automated metrics: never merge them into the evaluation gate.
- Until a person has reviewed the rows, the documentation reports human review as `NOT_RUN`.
