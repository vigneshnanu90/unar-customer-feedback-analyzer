# AI SaaS development template

Turn a product brief into a validated build plan, then use a coding assistant to implement and verify the product. Start with one checkout per product. The framework works for AI and conventional SaaS, browser applications and API-only products.

**What runs locally** — A Python planner validates technology choices, generates the implementation blueprint (PRP), selects relevant tasks, tracks dependencies and checks evidence for changes. The coding assistant writes the application using the selected instructions. There is no hosted agent service, bundled production application or automatic deployment.

## Start a product

Use Python 3.11 or newer. The planning tools need only the standard library.

### Optional Claude Code and Codex switching

The normal Claude Code, Codex and offline workflows work independently. To use one terminal with shared progress, open a **separate product checkout** and run this command for local development.

```powershell
python scripts/session_manager.py start --edit
```

Select one installed CLI or explicitly choose **Automatic** when both are installed. Automatic mode can send saved context and project data to both providers. It switches only on recognized usage limits. Type `/idea` for a new product or enter your current task. Omit `--edit` for review mode. See the [session guide](SESSION-GUIDE.md) for VS Code tasks, privacy, permissions and recovery.

### Codex quick start in VS Code

[Create a separate product folder](CODEX-GUIDE.md#2-create-a-separate-product-folder) and open it in VS Code. Choose **Terminal → New Terminal** and run this command in PowerShell from the product root.

```powershell
codex.cmd "Read MASTER-PROMPT.md completely. Ask me for my product idea first and wait for my response. Then use my answer as the PRODUCT IDEA and follow all 14 sections of the master prompt, using the applicable agents, skills and MCP tools with their defined approval controls."
```

Codex reads the [master prompt](MASTER-PROMPT.md) and waits for your product idea. Describe who the product helps and what they need to do. Review the plan before approving the build.

#### Use separate planning and build prompts instead

Run `codex` (or `codex.cmd` on Windows) in the product folder. Use `/mcp` inside Codex to check available tools. Replace the bracketed text and paste this first prompt into Codex.

```text
Read AGENTS.md and follow .claude/commands/setup-project.md.
I want to build [product] for [users] so they can [outcome].
Ask me about the key decisions, recommend a starter and update INITIAL.md
and project.json. Follow .claude/commands/generate-prp.md to generate the
plan. Show me the PRP path, first ready task and required checks.
Stop for my review before building or calling external services.
```

Once you approve the plan, send this second prompt.

```text
Follow .claude/commands/execute-prp.md for the approved PRP.
Work through ready tasks using the assigned roles and skills. Apply the
MCP approval rules, test each change and record handoffs. Report blockers
and verification results. Do not push or deploy.
```

See the **[full Codex guide](CODEX-GUIDE.md)** for installation, a worked example, optional subagents, MCP approvals, resuming a build and release checks.

### Claude Code

In Claude Code run these project commands in order, replacing the example path with the one reported by the planner.

```text
/setup-project
/generate-prp INITIAL.md
/execute-prp PRPs/team-knowledge-prp.md
```

For other assistants, start with [AGENTS.md](AGENTS.md) and ask it to follow the same [setup](.claude/commands/setup-project.md), [planning](.claude/commands/generate-prp.md) and [execution](.claude/commands/execute-prp.md) instructions. Role briefs are portable. Delegation depends on host capabilities and user permission. One session can perform the roles in order.

### Try the planner without an AI account

In a fresh checkout run one initializer. Choose [basic](examples/basic.json) for a no-AI web app, [knowledge](examples/knowledge.json) for multilingual retrieval with an optional marketing scene or [actions](examples/actions.json) for an API with tool approvals. The [incompatible fixture](examples/incompatible.json) is intentionally invalid.

```sh
python scripts/factory.py init knowledge
```

Replace the sample choices in `project.json` and fill in [INITIAL.md](INITIAL.md). Keep the slug stable. Use plain JSON with the [schema](schemas/project.schema.json) and [catalog](catalog/technologies.json). Keep credentials out of these files. Empty model and region values allow offline planning only.

```sh
python scripts/factory.py plan
python scripts/factory.py status
```

The generated files are `PRPs/<slug>-prp.md`, `PRPs/<slug>/tasks.json` and `PRPs/<slug>/contracts.md`. Save decisions in the inputs. The planner refuses to overwrite manual output edits. The first available task is product discovery. See the [execution guide](.claude/commands/execute-prp.md) to continue building.

For an independent offline example run `python examples/knowledge_demo.py`. This [in-memory fixture](examples/knowledge_demo.py) simulates a verified user, scoped passage lookup, source validation and credit accounting. It returns a cited answer and an abstention. It uses a deterministic model substitute and synthetic credits. Real applications require server-side identity, durable transactions, live evaluations and provider-specific cost reconciliation.

## How the framework works

| Step | Decisions and outputs |
|---|---|
| Discover | Product outcome, users, markets, privacy, business model, acceptance examples |
| Configure | Stack, tenancy, authentication, AI workflow, provider, tools, budgets and visual direction |
| Plan | Versioned profile, contract checklist, tasks, dependencies and required release gates |
| Build | Specialist implementation, scoped outputs and integration by one coordinator |
| Evaluate | Browser and API checks, model quality, permissions, cost and fallback behavior |
| Release review | Current evidence, owner decisions, monitoring, recovery and rollback |

The two candidate stacks share FastAPI, SQLAlchemy, Alembic and PostgreSQL. The browser profile adds React, TypeScript and Vite. Select a direct provider, structured output, RAG, tools, media or bounded multi-agent workflows as the product requires. Use only compatible [catalog options](catalog/README.md). Candidate profiles still need real product builds and provider validation. Planned stacks are rejected before generation.

### Roles and skills

The [registry](catalog/agents.json) maps 12 roles to task IDs, files, default scopes and skills. Only enabled capabilities appear in the graph. Claude wrappers under `.claude/agents/` point to canonical briefs under `agents/`.

| Work | Instructions |
|---|---|
| Plan and coordinate | [Discovery](skills/discovery/SKILL.md), [architecture](skills/architecture/SKILL.md), [orchestration](skills/orchestration/SKILL.md) |
| SaaS foundation | [Backend](skills/backend/SKILL.md), [database](skills/database/SKILL.md), [billing](skills/billing/SKILL.md) |
| Customer AI | [AI runtime](skills/ai-runtime/SKILL.md), [AI evaluation](skills/ai-evaluation/SKILL.md) |
| Experience | [Design system](skills/design-system/SKILL.md), [frontend](skills/frontend/SKILL.md), [motion and 3D](skills/motion-3d/SKILL.md), [accessibility](skills/accessibility/SKILL.md) |
| Verification and operations | [Testing](skills/testing/SKILL.md), [privacy and security](skills/security-privacy/SKILL.md), [deployment](skills/deployment/SKILL.md), [observability](skills/observability/SKILL.md) |

The design workflow compares two directions before implementation. Choose restrained components, Motion, GSAP, Rive or rendered video independently of optional Spline or React Three Fiber scenes. Keep the primary task usable without motion or GPU access. Select a semantic alternative for workspace scenes.

### Automatic MCP selection

The 12 roles choose an intent for the current objective. The planner filters each task by product features and allowed services, then writes exact candidate tools, controls and local fallbacks to tasks.json. The parent session checks which tools are actually available before dispatch. See [routing instructions](skills/mcp-routing/SKILL.md), [approval rules](rules/mcp.md) and [the reviewed catalog](catalog/mcp.json).

| Work | First choice | Boundary |
|---|---|---|
| Issues, code and review | GitHub | Read-only |
| Design and brand | Figma, Canva | Scoped references, review new assets |
| Media and scenes | Higgsfield, Blender | Quote before spending, inspect code and scene paths |
| Integration discovery | Composio | Schema first, no bypass of a direct service |
| Database metadata | Supabase | Read-only, migrations drafted locally |
| Browser verification | Playwright | Isolated synthetic test sessions |
| Incident investigation | Sentry | Redacted and scoped access |
| Deployment checks | Vercel | Separate approval for deployment or rollback |

Omit the optional top-level `mcp_servers` field to consider all ten services. Set `"mcp_servers": ["github", "playwright"]` to narrow the catalog, or `"mcp_servers": []` for local-only work. Existing manifests remain valid. Re-run plan after changing the policy or manifest. These controls apply to development agents separately from runtime `ai.tools`.

After planning, preview the first task's choices. A parent session may supply a fresh inventory of native names, for example `{"github":["list_issues"]}` in the ignored .runs directory.

```sh
python scripts/factory.py mcp product
python scripts/factory.py mcp product issues --inventory .runs/mcp-tools.json
```

The CLI is offline. It returns routing decisions and never calls services. Only the host coordinator can dispatch through live MCP connections. An approval-required result must stop before invocation. Use the [action preview](templates/mcp-approval.md), require an explicit decision and keep native service restrictions enabled.

### Checkpoint and review

Only the parent session records results. Use project-relative paths to an actual [handoff](templates/handoff.md) and all completed output files. The following paths illustrate the format. Create the real documents through the assigned task first.

```sh
python scripts/factory.py record product reports/product-handoff.md docs/product/scope.md
python scripts/factory.py resume
```

Checkpoints in `.runs/` are local and ignored by Git. A changed brief or manifest creates a different plan. Missing or changed files invalidate affected tasks and their dependents. Recheck existing work before resuming on another machine. The tracker checks recorded paths only. Maintain permissions and review diffs separately.

After all tasks finish, run actual product tests. Follow the [release policy](rules/release.md) and submit one [evidence report](templates/evidence.json) per required gate with supporting files.

```sh
python scripts/factory.py evidence reports/contracts.json
python scripts/factory.py verify
python scripts/factory.py release-check
```

These checks fail when required evidence is missing or stale. Release review additionally requires non-local hosting and resolved live AI choices if applicable. Passing recorded checks does not certify a product, verify report accuracy or deploy anything.

| Additional Claude command | Purpose |
|---|---|
| [/route-mcp](.claude/commands/route-mcp.md) | Preview the scoped tool and approval decision |
| [/resume-build](.claude/commands/resume-build.md) | Continue the current dependency graph |
| [/verify](.claude/commands/verify.md) | Execute applicable product checks and review evidence |
| [/release-check](.claude/commands/release-check.md) | Assess launch readiness |
| [/review-stack](.claude/commands/review-stack.md) | Review new technologies, costs, compatibility and support windows |

## Maintain the template

Run these from the repository root. The [CI workflow](.github/workflows/template.yml) runs the template tests on Linux and Windows. The tests use temporary projects and synthetic data, require no network or model credentials and leave this checkout unconfigured.

```sh
python -m unittest discover -s tests/template -v
git diff --check
```

To add a capability, update the catalog, schema constraints, graph conditions, relevant role and skill, then add positive and incompatible fixtures. Test a generated application before promoting an option. Keep project-specific changes separate from reusable examples.
