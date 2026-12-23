---
name: frontend
description: Build typed responsive React screens and integrate accessible product workflows.
---

# Frontend

## Start with the contract

Use strict TypeScript and generated API types. Follow the chosen component system consistently. Chakra should use its own theme primitives. Tailwind profiles should use the selected tokens and reviewed shadcn components. No universal gradient, hover or entry effects.

## Deliver journeys

Create semantic page landmarks, meaningful actions and responsive layouts first. Include loading, partial, empty, error, blocked, offline, retry and completed states. Use locale-aware strings, dates and currency. Provide focus restoration, descriptive labels, live status and visible errors.

Use a same-origin API client for browser sessions. Include required CSRF controls on writes. Never place secrets or session credentials in web storage. Clear only app-owned cache state on logout or workspace switch. Keep server permission checks independent of navigation.

For AI runs show progress, a cancel action and what happens to usage. Render untrusted output safely. Validate source links. Present action previews with exact effects before approval. Lazy-load optional graphics only on selected routes.

Run type checking, component tests, browser journeys, accessibility review, bundle inspection and compact and wide screenshots. Include slow and unavailable provider states.

## Development tools

Start with referenced Figma frames. Compare the implemented view through Playwright on a scoped test origin. Inspect only synthetic browser state. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
