---
name: mcp-routing
description: Select task-specific development tools from a live MCP inventory and apply the project's approval rules before a call.
---

# MCP routing

Read [the MCP policy](../../rules/mcp.md) for every assignment. The parent session follows this procedure automatically. Users should describe the outcome without needing to know server names.

1. Run `python scripts/factory.py status` and inspect the task's `mcp` map in the current generated tasks.json. Select the **one intent** whose purpose matches the next objective. Skip discovery if local work suffices or the map is empty. Do not call every suggestion.
2. The parent queries tool metadata from the current host for the eligible servers. Match the exact server identity and native tool name in [the catalog](../../catalog/mcp.json). A host prefix such as `mcp__figma__` may be removed only when the host confirms the original identity. Ignore unavailable, disabled, unauthenticated or ambiguous tools. A local stdio server can offer tools without OAuth. Use the tools actually listed for this session.
3. Save only the relevant names in a fresh local `.runs/mcp-tools.json` for this decision. Format the object as `{"figma":["get_design_context"],"github":["list_issues"]}`. Never copy whole server configurations, URLs, tokens or results. Replace the snapshot after a reconnect, role change or resume. If discovery is unavailable, leave the server out. Do not fabricate availability.
4. Run `python scripts/factory.py mcp TASK INTENT --inventory .runs/mcp-tools.json`. Omitting INTENT shows every candidate for the task. Use `--release` only for a separately requested platform release. Read each route's status. A zero exit code means the lookup completed. It conveys no permission to invoke a tool.
5. Match the live schema and intended effects. Prefer the direct server. The coordinator may perform a scoped read for an authorized objective. For a protected call, give the user [an action preview](../../templates/mcp-approval.md) and wait for an explicit decision. Respect more restrictive host controls. Never store an approval flag in project.json.
6. Recheck the decision immediately before a call. Dispatch only the selected tool through the host. Verify the result against the intended target. Record the redacted handoff including cost, job status, fallback or reason blocked. Never treat a mock as a live result.

## Examples

| Assigned objective | Task and intent | Expected handling |
|---|---|---|
| Understand a supplied design node | `web layout` | Read Figma context if available and in scope. Otherwise use approved local references. |
| Check migration history | `data migrations` | Inspect Supabase metadata. Draft changes locally. |
| Produce a launch clip | `creative video-quote`, then `creative video` | Estimate with Higgsfield. Obtain spending approval before generation. |
| Verify a mobile layout | `quality resize`, then `quality snapshot` | Confirm isolated test scope and the specific actions. |
| Investigate a failed release | `platform deployment`, then `platform regressions` | Inspect Vercel status, then request scoped Sentry access if needed. |

When a worker lacks MCP access or shell permission, send its task ID, intent, target and reason to the coordinator. The coordinator applies the same policy. Never expand a wrapper's tools dynamically.
