# Task handoff — creative

- Run `f1a8e542aa661ae6`, task `creative`, role motion (sequential, main session), 2026-12-22, acceptance: restrained motion with static fallback
- Inputs: `docs/handoffs/design.md` (motion = "motion", reduced_motion = "static"), `design/design-system.md`
- Scope `frontend/src/creative/`. Changed: `frontend/src/creative/motion.tsx`.

## Decisions

- Three presets only: `PageTransition` (fade + 4 px rise, 200 ms), `FadeIn` (content replacing a skeleton), `drawerTransition` (200 ms slide for `Sheet`). Ease `[0.2, 0.8, 0.2, 1]`.
- `useReducedMotion()` → every preset becomes instant: static wrappers with no inline styles, `{ duration: 0 }` transitions; CSS also disables the skeleton shimmer under `prefers-reduced-motion`.
- No 3D, WebGL, parallax, autoplay or scroll-jacking; nothing animates layout, so no CLS.

## Tests

- `src/test/motion.test.tsx`: reduced-motion presets are instant and render without inline transform/opacity — passed (part of the 14 vitest tests).

## Unverified / risks

Visual check of transitions in a real browser happens in `quality`. Next owner: integrate.

## Development tools used

Local only. No MCP calls.
