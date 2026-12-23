---
name: observability
description: Add redacted telemetry, operating targets and rollback drills.
---

# Observability

## Instrument

Use [OpenTelemetry](https://opentelemetry.io/docs/) traces, structured logs and metrics with request and run IDs. Correlate jobs and model calls without logging secrets, prompt content or private documents. Limit cardinality and access. Set retention for traces and audit events separately.

Monitor availability, p95 latency, error and timeout rates, queue depth, time to first useful result, rejected requests, model cost, quota usage and provider health. Record model, prompt and retrieval versions. Keep high-cardinality identifiers out of metric labels.

## Operate

Define alert thresholds, service targets, recovery time and recovery point objectives with owners. Run a controlled provider outage, stale queue and restore rehearsal in isolation. Check safe cancellation, feature flags, fallback policy and rollback to known code, data-compatible schema and prompt versions. Attach timestamps and measured recovery to release evidence.

## Development tools

Use Sentry only for a specific approved organization, project and time window. Keep traces and raw event payloads out of handoffs. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
