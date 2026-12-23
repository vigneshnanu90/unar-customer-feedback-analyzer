---
name: ai-evaluation
description: Evaluate output quality, cost, privacy and model regressions.
---

# Ai Evaluation

## Establish a baseline

Use templates/evaluation.md and a versioned, synthetic or consented dataset. Cover ordinary tasks, no evidence, ambiguity, unsupported requests, conflicting sources, other tenants, deleted records and each supported language. Separate a tuning subset from held-out cases. Determine thresholds with the product owner before evaluation.

## Measure

- Structured output requires valid schemas and correct fields.
- Grounded output requires retrieval recall, authorized citations, factual support and correct abstention. A real source ID alone does not establish support.
- Actions require correct recipients, fresh approvals and exactly-once effects.
- Multimodal and multi-agent workflows require per-format or per-step error rates and cost relative to a simpler baseline.

Run deterministic checks on every change. Run repeated live comparisons on approved models before rollout using a pinned dataset, prompt, model ID, parameters and retrieval version. Consider [Promptfoo](https://www.promptfoo.dev/docs/configuration/expected-outputs/) and independently sampled human review. Report denominators, variation, p95 latency, cancellation, cost per accepted result and language-level regressions.

Any observed unauthorized disclosure, unapproved action or duplicate charge blocks release. Keep credentials and raw customer content out of reports. Fixture passes cannot substitute for missing live results.

## Development tools

Use synthetic data first. Separate model evaluation, generation quotes and paid submissions. Approval for one job never extends to a batch. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
