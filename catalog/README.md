# Technology maintenance

The wizard reads [technologies.json](technologies.json). Profile entries list compatible UI, motion and scene options. Other families are in options. A candidate is available for planning and agent implementation. A planned profile is blocked. Promote a supported profile only after fresh generation and a passing end-to-end fixture matrix. No profile ships with a production guarantee.

| Family | First choices and reference docs | Evaluate separately |
|---|---|---|
| Application | [FastAPI](https://fastapi.tiangolo.com/), [React](https://react.dev/), [Vite](https://vite.dev/), [PostgreSQL](https://www.postgresql.org/docs/current/) | Next.js, Vue, Django, alternate databases |
| AI | Direct adapters or [Pydantic AI](https://pydantic.dev/docs/ai/models/overview/), [pgvector](https://github.com/pgvector/pgvector) | [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) for resumable steps, [MCP](https://modelcontextprotocol.io/docs/getting-started/intro) for restricted tools |
| Design | [Tailwind](https://tailwindcss.com/), [shadcn/ui](https://ui.shadcn.com/), [Chakra](https://chakra-ui.com/) | See [motion options](../skills/motion-3d/SKILL.md) for licensing and performance checks |
| Payments | [Stripe](https://docs.stripe.com/), [Paddle](https://developer.paddle.com/), [Dodo](https://docs.dodopayments.com/) | Verify country eligibility, tax responsibility and currency support per project |

For each enabled dependency keep a decision record using [the template](../templates/decision.md). Review monthly, on urgent advisories, major version changes and model deprecations. Reconcile runtime compatibility and model features before enabling live calls. A catalog name is a selection for the coding agents, not a bundled integration. Preserve old lockfiles and tested model settings until a measured upgrade is approved.

## MCP compatibility

[The routing catalog](mcp.json) maps a narrow, reviewed subset of tools to intent names. [The role registry](agents.json) assigns those intents to tasks. Keep the server enum in the project schema synchronized. Confirm canonical identity and exact native tool name in live discovery before adding a route. Check cost, side effects, project constraints, read restrictions, fallback and approval class. Changes to read operations also require review of the read allowlist in scripts/mcp_routes.py. Test the positive, missing, denied and fallback cases. Never grant a new tool by prefix or wildcard.
