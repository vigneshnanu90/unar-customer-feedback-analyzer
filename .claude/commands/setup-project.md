# Configure a product

Read AGENTS.md, INITIAL.md, catalog/technologies.json, skills/discovery/SKILL.md and schemas/project.schema.json. Preserve existing answers. Never rewrite shared policy. Use a short conversation in the user's language. Offer a recommended route with reasons and an advanced route for explicit technology selection.

1. Collect outcome, primary user, modules, non-goals and acceptance examples. Establish markets, locales, data class, retention, identity, ownership and recovery expectations. Distinguish verified constraints from assumptions.
2. Show available profiles with status and trade-offs. Collect hosting, billing and payment choices. For a planned or missing option explain what needs a new adapter and tests. Never silently substitute another stack.
3. Ask about AI only where useful. Show workflow, provider, model, permitted region, retrieval, tools, approval, step and USD limits. Leave model and region empty for fixture-only use. Never ask for API keys in chat.
4. For web projects offer two visual directions using the same content. Follow skills/design-system/SKILL.md and skills/motion-3d/SKILL.md. Select components, motion technology, scene, surface and fallback. Show loading and licensing trade-offs. For API projects choose none for visual fields.
5. If project.json is absent run `python scripts/factory.py init basic`, substituting knowledge or actions when closer. Replace all sample assumptions. Edit INITIAL.md and project.json together. Keep configuration as plain JSON, one project per checkout. Validate by running `python scripts/factory.py plan` after reconciling choices. Inspect the diff and report resolved decisions, blocked choices and generated paths.
6. Continue with /generate-prp INITIAL.md when requested. Setup does not create application code.

## MCP policy

Collect project scope for development integrations separately from product runtime integrations. Offer automatic matching, a restricted subset of catalog servers or local only. Set the optional project.json `mcp_servers` list before running plan. Never prompt for credentials or assume the current machine's connections. Follow [the shared policy](../../rules/mcp.md).
