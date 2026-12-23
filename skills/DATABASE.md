# DATABASE guide

Read the [canonical database skill](database/SKILL.md) before implementation. Apply the selected project profile and [engineering rules](../rules/engineering.md). This compatibility entry point keeps older PRP references working.


For workspace tenancy model users, organizations and memberships with unique member pairs. Scope rows, foreign keys, unique constraints and search indexes by organization. For personal tenancy use an owner key. Model access to shared records explicitly. Never trust the client to authorize a scope.
