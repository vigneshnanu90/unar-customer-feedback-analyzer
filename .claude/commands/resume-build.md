# Resume a build

Run `python scripts/factory.py resume`. Inspect the active run ID, ready tasks, pending work and quality gates. Read matching PRPs/<slug>/tasks.json and review local edits. If inputs changed, preserve user changes and rerun /generate-prp. If a checkpoint is absent, audit the existing files before repeating work. Avoid duplicate migrations, events and provider calls. Continue the ready tasks using the execute-prp procedure. Never mark a task complete by inference.

## MCP policy

Refresh host discovery and run route-mcp for the newly ready task. Discard stale inventory and approval state. Reconcile existing actions by their redacted references. Never replay paid jobs, deployments or writes on resume. Follow [the shared policy](../../rules/mcp.md).
