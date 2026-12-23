# TESTING guide

Read the [canonical testing skill](testing/SKILL.md) before implementation. Apply the selected project profile and [engineering rules](../rules/engineering.md). This compatibility entry point keeps older PRP references working.


Turn acceptance IDs into checks before implementation. Use an isolated PostgreSQL service with ephemeral credentials and an explicit test URL. Verify the environment is disposable before setup. Apply real migrations and seed two principals. Use fake provider adapters by default.
