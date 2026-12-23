# Review release readiness

Follow /verify for the current revision. Read rules/release.md and templates/runbook.md. Run `python scripts/factory.py release-check`. Compare the tested artifact to the intended release. Confirm provider policy, region, budget, model version, secrets, production isolation, named owners, monitoring, incident contacts, backup restore and rollback evidence.

Publish a readiness summary locally with unresolved risks and the tested revision. Distinguish engineering checks from legal review and certification. Do not deploy or change provider settings. A passing command is one input to a human release decision.

## MCP policy

Verify redacted receipts against the intended artifact. This command performs no release actions. After a separate explicit release request, the parent may preview the platform deployment or rollback through route-mcp with --release, then obtain exact approval. Follow [the shared policy](../../rules/mcp.md).
