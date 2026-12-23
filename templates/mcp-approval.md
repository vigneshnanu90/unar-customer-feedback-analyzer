# MCP action preview

Show the user the details below in plain language. Omit credentials and sensitive material. Keep any necessary private diff in the trusted local review surface.

- Goal, plan ID, role, task, intent and proposed server/tool
- Exact account, workspace or organization, project, environment and destination
- Sanitized arguments, affected objects, local diff or reviewed code, and input or artifact digest
- Data leaving the workspace, expected effects and recovery steps
- Price estimate, hard maximum, units, model and quantity when applicable
- One execution only, expiry, deduplication reference and fallback if declined

Ask whether the user approves this specific action. Wait for a direct response through the host. A filled-in template never grants permission.

## Redacted receipt

Record the outcome, actor, decision time, non-secret reference, target, result verification, actual usage and residual uncertainty. Exclude tokens, private URLs, raw payloads and reusable approval material.
