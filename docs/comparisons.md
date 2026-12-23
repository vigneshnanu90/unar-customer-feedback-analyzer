# Week-over-week comparisons

**Compare weeks** (`/compare`) shows how this week's feedback differs from the week before, using verified numbers only. The same comparison feeds the dashboard toggle, the PDF report, the weekly email and Ask Unar.

## Weeks

- A week runs **Monday 00:00 to Sunday 23:59 in India time (Asia/Kolkata)**, by each review's own `date`.
- Three modes:
  - `latest` (default): the most recent week that has reviews, compared with the week before it.
  - `this_week`: the current India-time week compared with last week. If this week has no reviews yet, the page says so.
  - `custom`: any two weeks, `week` and `against`. Any date is normalised to its Monday.
- The URL holds only the mode and two dates (`/compare?mode=custom&week=2026-12-14&against=2026-12-07`), so every comparison can be linked and nothing else leaks into it.

## Which reviews count

The comparison spans **every batch in the workspace**, never another workspace's reviews. The same review uploaded in two files is counted once:

- **Key:** platform + `review_id`, case- and space-insensitive.
- **Policy `latest_analysed_copy`:** keep the most recent copy that finished analysis. Ties are broken by newest analysis, then analysis ID.
- The page shows how many duplicates were removed.

Passing `analysis_id` limits the comparison to one batch. The dashboard toggle does this.

## Measures and how change is shown

| Measure | Unit of change | Better when |
|---|---|---|
| Reviews uploaded, reviews analysed | count, with relative % | neutral |
| Average star rating | stars (±0.00★), with relative % | higher |
| Positive / neutral / negative share | **percentage points (pp)** | higher / neutral / lower |
| HIGH urgency count and share | count / pp | lower |
| HIGH urgency still open | count | lower |
| Resolved count and share | count / pp | higher |

Some rules:

- **Shares change in percentage points.** 30% → 35% is **+5 pp**, never "+16.7%". Relative change is shown only for counts and the mean, and only when the earlier value is not zero.
- **No division by zero.** If the earlier week has no reviews the verdict is "No earlier data". A share needs analysed reviews in both weeks. A metric that is zero before and positive now is "New this week".
- **Verdicts:** improved, worse, no real change (less than 0.05 pp or 0.005★), changed (for neutral measures), new, no earlier data, no data this week.
- **Each verdict appears as an arrow, a signed change and a word.** The arrow gives direction, the word and colour say whether it's good, so meaning never depends on colour alone.
- Measures with fewer than **10 analysed reviews** in either week carry a "small sample" marker.

AI measures (sentiment, urgency, topics) use analysed reviews only. Reviews still pending or failed are counted and flagged in a warning, not silently dropped.

## Most improved and most deteriorated topic

The topic verdict uses **complaint share**: negative reviews whose main topic is that category, divided by all analysed reviews that week. The most improved topic is the largest fall in pp, and the most deteriorated is the largest rise. If either week has fewer than 10 analysed reviews, or nothing moved, the page says so instead of naming a topic.

Aspect comparisons (negative mentions per aspect) are shown separately. Their denominator is reviews analysed with aspect detection; see [ai-insights.md](ai-insights.md).

## Drill-down

Every topic, aspect, sentiment, urgency, platform and language row links to the matching reviews of the selected week across all batches. For example: `/reviews?scope=all&week_start=2026-12-14&category=packaging&sentiment=negative`.

- The review list shows the scope ("All batches · deduplicated · Week of …") and one removable chip per active filter.
- Only filter values and dates go into URLs. Review text never does.

## Optional AI explanation

**Explain the changes** asks the model to put the table into words.

- **Input:** the measures as a table of IDs, verdicts and directions, without the raw numbers' arithmetic.
- **Output:** a headline and up to five points. Each point must **cite one to four metric IDs** that exist in the table and must **contain no digits**. The figures stay in the table.
- **Validation:** guardrails reject any output with numbers or unknown IDs.
- **Caching:** results are cached per comparison fingerprint, provider and prompt version, so the same comparison is never paid for twice.
- **When unavailable:** with no provider the page shows "An explanation could not be written right now". The table is complete without it.
- **Demo mode:** the deterministic fixture writes the wording and it is labelled as demo.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/compare?mode=&week=&against=&analysis_id=` | Comparison payload (`ComparisonOut`) |
| GET | `/api/v1/compare/weeks?analysis_id=` | Weeks with reviews, newest first |
| POST | `/api/v1/compare/narrative?…` | Cached AI explanation (`ComparisonNarrativeOut`) |
| GET | `/api/v1/feedback/reviews?week_start=&…filters` | Deduplicated drill-down list |

The implementation lives in `backend/app/services/comparison.py`, `comparison_narrative.py`, `pool.py` and `feedback.py`. The tests are in `backend/tests/test_comparison.py`.
