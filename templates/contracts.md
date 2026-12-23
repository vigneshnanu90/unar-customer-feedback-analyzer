# Module contract

For each module in project.json assign an owner, scope, acceptance IDs and dependency list. Version changes in the architecture decision log.

| Contract | Required content |
|---|---|
| Data | Entities, scope, invariants, unique keys, retention, migrations and revocation |
| API | OpenAPI path, method, credentials, permissions, request, public response, errors and idempotency |
| Events | Schema, ordering, producer, consumers, retry limit and replay behavior |
| AI when enabled | Purpose, inputs, output schema, allowed tools, abstention, approval, cost and timeout |
| UI when enabled | Route, state transitions, loading, denial, fallback, cancellation, focus and localization |
| Tests | Acceptance ID, fixture, expected result, negative case, environment and evidence |

Include a working and denied example for each operation. Check generated clients against versioned server schemas. Update consumers and golden fixtures before accepting incompatible changes.
