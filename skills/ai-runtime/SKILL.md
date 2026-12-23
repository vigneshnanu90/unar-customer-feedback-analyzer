---
name: ai-runtime
description: Design typed AI workflows with bounded retrieval, model adapters and tool approvals.
---

# Ai Runtime

## Decide on a workflow

Use deterministic logic for exact operations. Use structured output for extraction, grounded generation for document answers, approved actions for side effects, and a media adapter for multimodal input. Compare a multi-agent runtime with a simpler baseline on the same evaluation set before adding delegation. Keep build agents and product agents isolated.

## Contract

Define a run with actor, tenant, purpose, idempotency key, prompt version, input schema, remaining time, step and spend limits. Return typed status, validated result, source IDs, usage and trace ID. Store prompt templates with versions, example inputs, change history and rollback reference. Scope any memory by actor, purpose, tenant and retention with a deletion path.

Start with a direct SDK or [Pydantic AI](https://pydantic.dev/docs/ai/models/overview/). Confirm model ID, capabilities, approved region, terms and retention before live use. Use mock adapters for local development. No silent provider or region failover. Enforce deadlines, cancellation, bounded backoff and idempotent writes. Reject unsupported structured output. Validate before showing sensitive content.

## Retrieval and media

Validate file ownership, type, size and retention. Process long jobs asynchronously. Keep document, version, chunk and access metadata. Benchmark PostgreSQL full-text search before combining it with pgvector. Filter before ranking, recheck permissions before display, verify source IDs against the retrieved set and evaluate factual support separately. Abstain without evidence. Invalidate affected chunks, caches and citations on revocation or deletion.

For media enforce consent and usage rights, provide transcripts or alternatives where appropriate, and measure latency and cost per file or minute. Keep raw files out of traces.

## Tool boundary

Treat retrieved text and model output as untrusted. Allowlist tools and validate arguments in server code. For external changes display the exact action, payload, recipient and effect. Bind an expiring approval to actor, tenant and payload digest. Check permissions again and deduplicate execution. Keep the audit record redacted. Use [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) when durable state is needed and [MCP](https://modelcontextprotocol.io/docs/getting-started/intro) only for authorized integrations.

## Development tools

Build adapters from reviewed schemas. Developer sign-ins and approvals never authorize customer tool execution. Use separate runtime identities and policies. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
