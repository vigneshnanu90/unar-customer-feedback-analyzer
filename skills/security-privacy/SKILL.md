---
name: security-privacy
description: Review permissions, privacy, data governance and AI safety before release.
---

# Security Privacy

## Scope and controls

Document assets, trust boundaries, actors, access matrix, data classes and processing regions. Trace collection, storage, model transfer, retention, backups, export, deletion and support access. List subprocessors and responsible reviewers. Map relevant [ASVS](https://asvs.owasp.org/) requirements and [GenAI risks](https://genai.owasp.org/llm-top-10/) to evidence using templates/risk-register.md.

Verify object authorization on every operation. Check session revocation, tenant-scoped queries, queue jobs, search filters, logs and caches. Confirm least-privilege credentials, dependency and secret checks, restricted CORS, controlled uploads, safe rendering, rate and cost limits. Use approved test environments with synthetic records.

Review model data boundaries, untrusted content handling, approved actions and refusal behavior. Keep model decisions separate from server authorization. Document human review and recourse for consequential decisions.

## Report

Record severity, impact, owner, mitigation, due date and retest evidence. Flag unresolved privacy, sector, jurisdiction or age-related requirements for qualified review. Do not grant automated certification. Coordinate remediation with implementers and independently retest.

## Development tools

Review GitHub diffs, Supabase advisors and deployment metadata within scope. Approve data access separately before retrieving Sentry evidence. Flag tool requests that would exceed permissions. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
