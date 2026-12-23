# Unar design system

Primary task: a support lead opens Unar at 9:30, sees what needs a reply today, and a manager reads last week's verified report in five minutes. Audience: Indian restaurant operations teams, English + Tamil readers. Brand: **Unar** with **உணர்** always shown together. Assets: original SVG mark (`design/brand/unar-mark.svg`, made for this project, no third-party license). Fonts: Inter and Noto Sans Tamil (SIL Open Font License 1.1, self-hosted through `@fontsource` packages with system fallbacks).

## Two directions compared on the same content

Content used for both: 200-review demo batch, HIGH inbox of 23 items including the long Tamil review "டெலிவரி ஒரு மணி நேரம் தாமதமாக வந்தது, உணவு முழுவதும் குளிர்ந்து போயிருந்தது…".

| | A. Quiet operations console (selected) | B. Editorial insight board |
|---|---|---|
| Layout | Collapsible left sidebar, compact header with batch picker, 4 KPI cards, 2×2 chart grid, tables | Wide single column, large serif headlines, narrative cards with charts embedded |
| Density | High: triage table fits 12 rows at 1440×900 | Low: 4–5 items per screen |
| Typography | Inter 14/20 body, 600 weight headings, tabular numbers | Display serif 32/40 headings, Inter body |
| Tamil | Noto Sans Tamil at the same size, line-height 1.6 for Tamil runs | Serif has no Tamil glyphs → mixed-script mismatch |
| Fit | Daily triage, scanning, keyboard use | Reading once a week |

**Decision:** A for the application shell and all triage screens. B's editorial treatment is reserved for the weekly report body only (narrow 720 px measure, larger type, verified-number blocks separated from prose), as the product brief requires. Usability review with restaurant staff is still pending.

## Tokens

Semantic tokens live in `design/tokens.json` (DTCG format) and are mapped to Tailwind theme variables in `frontend/src/index.css`.

| Token | Value | Use |
|---|---|---|
| `color.bg` | `#F8FAFC` slate-50 | App background |
| `color.surface` | `#FFFFFF` | Cards, tables, drawer |
| `color.border` | `#E2E8F0` slate-200 | 1 px borders |
| `color.text` / `text-muted` | `#0F172A` / `#475569` | Body / secondary (7.4:1 on white) |
| `color.primary` | `#4F46E5` indigo-600 (6.3:1 on white) | Primary actions, active nav, focus ring |
| `color.positive` | text `#047857` on `#ECFDF5` | Positive sentiment badge (icon ThumbsUp) |
| `color.neutral` | text `#475569` on `#F1F5F9` | Neutral sentiment (icon Minus) |
| `color.negative` | text `#BE123C` on `#FFF1F2` | Negative sentiment (icon ThumbsDown) |
| `color.urgent-high` | text `#B91C1C` on `#FEF2F2` | HIGH urgency (icon AlertTriangle + word "High") |
| `color.urgent-medium` | text `#92400E` on `#FFFBEB` | Medium |
| `color.demo` | text `#6D28D9` on `#F5F3FF` | "Demo · fixture results" label |
| chart series | `#059669` positive, `#94A3B8` neutral, `#E11D48` negative; categories `#4F46E5 #0284C7 #0D9488 #D97706 #7C3AED #DB2777` | Never the only carrier of meaning: legends + table alternative |
| radius | 6 / 10 / 14 px | inputs / cards / drawer |
| spacing | 4 px base: 4 8 12 16 24 32 48 | |
| elevation | `0 1px 2px rgb(15 23 42 / .06)`, drawer `0 16px 48px rgb(15 23 42 / .18)` | |
| focus | 2 px indigo-600 ring + 2 px white offset | All interactive elements (`:focus-visible`) |
| motion | 150 ms (hover), 200 ms (drawer, page), ease `cubic-bezier(.2,.8,.2,1)` | Reduced motion → 0 ms, no transforms |

Status badges always combine **icon + word + colour** so meaning survives colour blindness and greyscale printing.

## Screen inventory

| Route | Layout and hierarchy | States | Keyboard and focus | Motion | Fallback |
|---|---|---|---|---|---|
| `/` (entry) | Brand, tagline, two actions: **Try demo**, **Upload CSV**; recent batches | loading, empty history | Tab order: Try demo → Upload → history | fade-in 200 ms | static |
| `/dashboard` | Batch picker + date range; KPI row (reviews analysed, mean rating with denominator, negative share, HIGH open); sentiment donut, category bars, platform bars, daily trend; failed rows banner | no batch, loading skeletons, processing (progress bar), partial (failed banner + retry), empty date range, error with retry | Chart bars and legend items are buttons → `/reviews?…` filter; each chart has a "View as table" toggle | none on charts (no animation) | table view |
| `/upload` | Drop zone + file button, column requirements, template download; after validation: summary counts, exclusion table with row numbers and reasons, preview table, **Start analysis** | idle, validating, rejected file (typed error list), all rows invalid (start disabled), success | Drop zone is a labelled button; errors announced via `role="alert"` | none | — |
| `/reviews` | Search, filter bar (date, platform, language, rating, category, urgency, sentiment, status), TanStack table on desktop, cards < 768 px, pagination | loading, empty filter result with "clear filters", denied (404 → batch not found) | Rows are buttons; Enter opens drawer; Esc closes and returns focus to the row | drawer slide 200 ms | instant |
| `/urgent` | Same list fixed to `urgency=high`, open first, resolve inline | inbox zero celebration (static), loading | `R` not bound (avoid surprises); explicit buttons | — | — |
| drawer | Source (platform, date, rating, review ID), original text (`lang` set when Tamil), summary, six fields, draft reply with **Copy** and "Human review required — never posted automatically", Resolve / Reopen | copy success toast, resolve pending, needs_review explanation | `role="dialog"`, focus trap, Esc, focus returns | slide | instant |
| `/reports` | Week picker (Mon–Sun IST); editorial column: verified numbers block (pandas), complaints (ranked, with count and linked IDs), praises, exactly three actions | insufficient data, generating, demo label | Review ID chips are links to the drawer | — | — |
| `/history` | Table of batches: file, created, mode, status, counts; actions View, Resume (retry failed), Export, Delete (confirm dialog) | empty, deleting, delete failed | Confirm dialog with Cancel focused first | — | — |

Responsive: compact < 768 px (sidebar becomes a sheet, cards instead of tables, KPI 2×2), intermediate 768–1279 (collapsed icon sidebar), wide ≥ 1280 (expanded sidebar, 4 KPI columns).

## AI review UX

Every AI-derived field sits beside its source text. Drafts are labelled "Suggested reply — review before sending", copy-only, never sent. Rows that exhausted retries show "Needs review" with the reason (rate limited, timeout, invalid output) and a batch-level **Retry failed rows**. Fixture results carry the violet **Demo · fixture results, not live AI** label on the header, dashboard, drawer, report and export filename.

## Localization

English and Tamil UI strings (`frontend/src/i18n`). Language switch in the header; `<html lang>` follows it. Report summaries stay in English (brief). Tamil strings are machine-drafted and **pending native-speaker review** (owner). Dates use `en-IN` / `ta-IN` formatting, India time for week boundaries.
