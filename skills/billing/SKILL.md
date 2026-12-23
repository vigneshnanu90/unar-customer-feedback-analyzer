---
name: billing
description: Implement entitlements, usage limits and replay-safe payments.
---

# Billing

## Model

Keep subscriptions, plan versions, permissions, quota reservations, usage ledger and provider events separate. Choose a no-payment usage ledger for internal metering. Keep free, seat, subscription, credit and metered rules explicit. Store money in documented currency units. Avoid floating-point money arithmetic.

## Execute once

Verify membership, entitlement and capacity server-side before starting work. Reserve the worst allowed cost atomically under a unique run key. Settle measured usage once, release unused capacity on failure and reconcile ambiguous outcomes. Keep provider cost distinct from user price.

For enabled payment adapters verify event signatures from raw payloads. Deduplicate provider event IDs transactionally. Handle retries, delayed delivery, refunds, cancellations and failed invoices. Never grant access from a browser redirect alone.

Verify concurrent quota requests, duplicate callbacks, partial streams, refunds and tier changes using provider test mode or synthetic fixtures. Reconcile ledger totals and document discrepancies.

## Development tools

Use local replay fixtures. Never reach payment operations through a generic integration to bypass the approved billing workflow. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
