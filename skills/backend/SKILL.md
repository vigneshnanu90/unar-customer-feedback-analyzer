---
name: backend
description: Build a typed FastAPI application, secure sessions and authorized services.
---

# Backend

## API foundation

Declare every setting, including allowed origins, and validate it at startup. Use same-origin routing where possible. Allow explicit development origins only. Register each resource under /api/v1 once. Return public response models. Never serialize credential fields, tokens or unrestricted user records.

## Identity

For browser sessions issue opaque server-side sessions with Secure, HttpOnly and appropriate SameSite attributes. Enforce CSRF protections for writes and revoke on logout. Use a maintained password library and approved modern hash where passwords are enabled. For OIDC validate state, nonce, PKCE, issuer and audience using a maintained library. For services validate audience, expiry and scopes on every call. Generate only selected flows. Read [OWASP session guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

## Service boundaries

Resolve membership before accessing resources. Query using both ownership and resource key. Apply the same check to exports and background jobs. Enforce schema size limits, rate limits and idempotency before mutations. Wrap changes and usage events in a transaction or reliable outbox. Use sanitized error responses.

Test another account's object, revoked membership, expired session, missing CSRF protection, invalid payloads, replay and response field allowlists. Verify health routes without disclosing internal details.

## Development tools

Prefer local contracts, then scoped GitHub and Supabase metadata. Use a single schema-checked Composio action only when no direct route covers the requested service. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
