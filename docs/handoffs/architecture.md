# Task handoff — architecture

- Run `f1a8e542aa661ae6`, task `architecture`, role architect (sequential, main session), 2026-12-22, acceptance AC-1…AC-6
- Inputs: `docs/handoffs/product.md`, `docs/product/brief.md`, `INITIAL.md`, `project.json`
- Scope `contracts/`, `docs/architecture/`. Changed: `contracts/api.md`, `docs/architecture/overview.md`, this handoff.
- Decisions D1–D9 in the overview. Contract deviation agreed with the coordinator: the machine-readable `contracts/openapi.json` is generated from the implemented app during `integrate` (it is derived, not hand-authored) and compiled into `frontend/src/api/schema.ts`.
- Tests: documentation task. Contract conformance is verified later by `backend/tests/test_contract.py` (OpenAPI paths) and the TypeScript build of the generated client.
- Next owners: database (models/migrations), platform, backend, ai, frontend.

## Development tools used

Local only. No MCP calls.

## Update 2026-12-23

D7 now names the OpenAI adapter (gpt-4o-mini) as the chosen live provider, the per-invocation cost guard (retries included) and the rule-based urgency floor.
