---
name: accessibility
description: Review WCAG 2.2 AA, internationalization and real-device performance.
---

# Accessibility

## Test primary journeys

Apply [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/) across pages and complete processes. Inspect landmarks, accessible names, text alternatives, contrast, visible focus, keyboard order, dialog escape, field errors, touch target sizing and zoom reflow. Include captions, pause and reduced motion. Announce meaningful progress without reading every streamed token.

Externalize messages. Use locale-sensitive pluralization, dates, numbers, currency and time zones. Support appropriate language attributes, text direction and mixed-language content. Verify glyph coverage and long strings with native reviewers where available.

Run automated accessibility scans plus manual keyboard and screen reader checks. Keep device and browser versions in the report. Review condensed and wide screenshots.

## Performance

Define route-level payload budgets. At the 75th percentile target LCP ≤ 2.5 s, INP ≤ 200 ms and CLS ≤ 0.1. Separate [field measurement](https://web.dev/articles/defining-core-web-vitals-thresholds) from lab regression tests. Record issues by device. Never claim field success before sufficient observations.

## Development tools

Use approved Playwright snapshots for automated observations. Record manual keyboard and assistive technology results separately. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
