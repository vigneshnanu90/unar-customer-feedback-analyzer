# BACKEND guide

Read the [canonical backend skill](backend/SKILL.md) before implementation. Apply the selected project profile and [engineering rules](../rules/engineering.md). This compatibility entry point keeps older PRP references working.


Declare every setting, including allowed origins, and validate it at startup. Use same-origin routing where possible. Allow explicit development origins only. Register each resource under /api/v1 once. Return public response models. Never serialize credential fields, tokens or unrestricted user records.
