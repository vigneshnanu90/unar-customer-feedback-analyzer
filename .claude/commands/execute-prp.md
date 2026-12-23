# Execute an approved PRP

Use the supplied PRP path $ARGUMENTS and the matching project.json slug. Reject unrelated paths or stale plans. With --resume use the same procedure. Read AGENTS.md, agents/ORCHESTRATOR.md and skills/orchestration/SKILL.md.

1. Run `python scripts/factory.py status`. Read the plan, tasks.json and assigned role briefs. Compare scope to the user's instructions. Inspect existing work and available runtimes. Preserve unrelated edits.
2. Select only ready tasks. The main session coordinates. When authorized and supported, delegate independent tasks with disjoint paths to the named project agents. Otherwise execute roles sequentially. The parent alone updates checkpoints. Never dispatch one process per module without checking ownership.
3. Give each role the resolved manifest, upstream handoffs, acceptance IDs, allowed paths, selected skills, time and cost limits. Implement actual files and tests. Start with one working journey. Use contract mocks for unfinished dependencies. Scaffold the selected profile following skills/architecture/SKILL.md. Do not include unused providers or graphics dependencies.
4. Check results against the contract, then save a handoff using templates/handoff.md. Run `python scripts/factory.py record TASK HANDOFF OUTPUT...` with the ready task ID and actual relative paths to all owned deliverables. A handoff alone is insufficient. Repeat status after each checkpoint. Stop dependent work on a failure and continue independent work.
5. The orchestrator integrates shared entry points and locks. QA and security independently inspect the integrated tree. Send issues to owners and rerun invalidated work. Follow /verify and report delivered paths, execution modes, test evidence, skipped work and blockers. Keep release separate.

## MCP policy

For each ready task automatically invoke the route-mcp procedure before external work. Match one objective at a time. Supply workers with the filtered intent map and have the parent handle discovery and dispatch. Honor blocked decisions. Keep release operations separate. Record actual outcomes in the handoff. Follow [the shared policy](../../rules/mcp.md).
