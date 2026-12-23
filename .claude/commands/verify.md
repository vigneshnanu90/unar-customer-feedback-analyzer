# Verify the integrated product

1. Read rules/release.md, skills/testing/SKILL.md and the generated gate list. Run `python scripts/factory.py status`. Finish or report pending tasks first.
2. In an isolated environment actually execute applicable checks using the selected profile, lockfiles and product test scripts. Inspect CI output, manual reviews and known defects. Keep fixture and paid live evaluations separate. Never record a pass for missing evidence.
3. For each gate save a redacted JSON report using templates/evidence.json, plus the referenced artifact files. Record each with `python scripts/factory.py evidence reports/GATE.json`. Report failures even if other checks pass.
4. Run `python scripts/factory.py verify`. Return exact commands, results, measured coverage, AI metrics, missing artifacts and remediation owners. Do not deploy.

## MCP policy

Use route-mcp during the ready quality and review tasks for live checks. After recording those tasks inspect their evidence only. If implementation changes, invalidate and rerun affected tasks first. Never infer a passing gate from tool availability, local mocks or an approval. Follow [the shared policy](../../rules/mcp.md).
