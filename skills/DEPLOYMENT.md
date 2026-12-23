# DEPLOYMENT guide

Read the [canonical deployment skill](deployment/SKILL.md) before implementation. Apply the selected project profile and [engineering rules](../rules/engineering.md). This compatibility entry point keeps older PRP references working.


Generate a product-specific workflow separate from template CI. Pin runtime and dependency versions. Install a locked Python dev environment and provision PostgreSQL with matching connection settings and readiness conditions before API tests. For web profiles install Node and run npm ci against the lockfile. Skip unused services for API profiles.
