# Task handoff — web

- Run `f1a8e542aa661ae6`, task `web`, role frontend (sequential, main session), 2026-12-22, acceptance: AC-1…AC-6 screens (journeys A1–A6)
- Inputs: `docs/handoffs/design.md`, `design/design-system.md`, `design/tokens.json`, `contracts/api.md`, `contracts/openapi.json`
- Scope `frontend/src/features/`, `frontend/src/components/`. Shared scaffolding written in the same pass and recorded under `integrate` (outside this task's paths): `frontend/src/api/*`, `src/i18n/*`, `src/lib/utils.ts`, `src/index.css`, `src/test/*`, `src/App.tsx`, `src/main.tsx`, `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig*.json`, `index.html`.

## Screens (routes)

| Route | Module | Notes |
| --- | --- | --- |
| `/` | entry, I demo | Try demo (labelled "Demo · fixture results, not live AI"), Upload CSV, recent batches |
| `/upload` | B | drop zone, file-level errors with row numbers, exclusions table, 20-row preview, start (idempotency key per validated upload) |
| `/dashboard` | A | 4 KPI cards (denominators shown), sentiment donut, category/platform/language bars, daily stacked trend; date range; every chart has a table view and keyboard-reachable legend buttons that drill into `/reviews?…` |
| `/reviews` | D | URL-synced filters (search debounced 300 ms, dates, 7 multi-selects), TanStack table ≥ md, cards on mobile, pagination, drawer via `?review=` |
| `/urgent` | E | same workspace, urgency fixed to high, defaults to open unless a status filter is chosen |
| `/reports` | F | week picker; editorial article (complaints, praises, exactly the actions returned) separated from the "Verified numbers" panel computed by pandas; review-ID chips link to the reviews search |
| `/history` | G, H | view, resume failed rows, Excel-safe CSV export, delete with confirm (Cancel focused first) |

Shell: collapsible sidebar (persisted), mobile nav sheet, batch picker, EN/தமிழ் toggle, mode badge, skip link, processing banner with live progress and "retry failed rows".

## Decisions

- Active batch held in `ActiveAnalysisProvider` (localStorage `unar.analysis`, falls back to newest).
- Every status = icon + word + colour; Tamil text gets `lang="ta"` for Noto Sans Tamil and line height.
- Drawer and nav use the shared `Sheet` (Radix Dialog: focus trap, Esc, focus returned to the row/card that opened it — fixed during this task after a failing test).
- Suggested replies are copy-only; nothing is posted or sent (drawer states this).
- Charts use `isAnimationActive={false}`; motion lives only in `src/creative`.

## Tests

- `npx tsc -b` → clean. `npm test` → 4 files, 14 tests passed (i18n parity/placeholders/dynamic keys, filter URL round-trip, badges, Sheet Esc + focus return, ConfirmDialog focus, reduced-motion presets). `npm run build` → OK (vendor 612 kB / charts 465 kB unminified-gzip 198/130 kB).
- Browser E2E, axe and screenshots: `quality` task.

## Fixes from browser E2E (integrate/quality, 2026-12-23)

- Status polling self-invalidation loop (progress never finished in the browser) — fixed in `src/api/hooks.ts`, regression test `src/test/hooks.test.tsx`.
- Requests racing ahead of the session cookie (401 on an immediate upload) — client middleware awaits the session.
- axe: text contrast (`slate-400` → `slate-500`), label/name mismatches (filter chips, row buttons, brand link), legend target size ≥ 24 px, keyboard-focusable scroll regions.
- Focus: table columns stable across URL changes (rows no longer remount), resolve/reopen is one persistent `aria-disabled` toggle so focus stays in the drawer.
- History renders cards below `md` (the 760 px table made the mobile page scroll horizontally).

## Unverified / risks

Bundle exceeds 500 kB per chunk warning threshold (split into vendor/charts). Translations into Tamil are first-pass and need native review.

## Development tools used

Local only (npm registry for packages). No MCP calls.

## Update 2026-12-23 (quality)

ESLint (react-hooks v7 rules) fixes: no setState in effects (derived week in ReportsPage, render-time sync in FilterBar, storage-only cleanup in ActiveAnalysis); `Sheet` remembers the opener through a `focusin` listener while closed and restores focus after close (also once on the next frame). Remaining warning: TanStack Table is not memoizable by the React Compiler (documented upstream).

Report theme counts use singular forms for one review (`report.shareOne`, `report.sharePraiseOne`, EN/TA).
