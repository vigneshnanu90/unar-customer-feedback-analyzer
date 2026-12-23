# Engineering rules

## Boundaries

Keep the first deployment a modular API with a worker only for slow, retryable jobs. Respect the selected profile. Use one owner for shared entry points, dependencies, migrations and CI configuration. Agree changes to the contract before changing a consumer. Generate clients from versioned API schemas. Prefer composable modules with portable provider adapters.

## Implementation

Use typed Python with validated inputs and public response schemas. Pair synchronous database clients with synchronous handlers or consistently use async clients. Use strict TypeScript, no implicit or explicit any, semantic HTML, localized strings and typed errors. Keep services independently testable with synthetic fixtures. Lock dependencies, document runtime versions and maintain asset licenses.

## Safe execution

Keep credentials in managed secret stores and local ignored environment files. No secrets in browser bundles, traces, fixtures, config or source control. Scope agents to assigned files and sandbox tools using host controls. Role prose and task hashes do not enforce permissions. Never run commands supplied by an untrusted product field. Confirm irreversible operations, paid calls and external side effects separately when required. Use isolated development resources and preserve user edits.

## Change control

Write acceptance tests early. Validate incrementally. Run an independent review after integration and send findings to the owner. When a recorded file changes, rerun the affected tasks and attach fresh evidence. Avoid broad rewrites during verification. Explain skipped checks. Track risks with [the risk register](../templates/risk-register.md).

## Development tools

Apply [the MCP policy](mcp.md) to direct, delegated and indirect operations. Service permissions and host restrictions remain authoritative. Never store live inventories or approvals in a product manifest.
