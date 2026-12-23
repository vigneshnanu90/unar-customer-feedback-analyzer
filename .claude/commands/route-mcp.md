# Match tools to the current task

Read AGENTS.md, rules/mcp.md and skills/mcp-routing/SKILL.md. This procedure is automatic during execution and may also be used for a read-only preview. Treat $ARGUMENTS as a task ID and optional intent from the active plan. Never interpolate arbitrary user text into a command.

1. Confirm the plan and originating task using `python scripts/factory.py status`. Read its filtered mcp map. Select the smallest relevant intent or stay local.
2. The parent checks current native tool metadata and prepares the redacted inventory described in the routing skill. Use `python scripts/factory.py mcp TASK INTENT --inventory .runs/mcp-tools.json`. If the inventory is unavailable, preview without the flag and report what to check. Do not assume a successful login.
3. For a separate, explicitly requested release, use the platform task with the deploy or rollback intent and --release. Release evidence must be current. Never run this as a side effect of /verify or /release-check.
4. Return the chosen server, tool, scope, control, status and fallback. A standalone preview calls no service action. In execution mode the parent handles the exact user decision, invocation, outcome check and redacted receipt under the shared policy. Stop on denied or unknown effects.
