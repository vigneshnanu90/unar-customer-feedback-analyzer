# Build an AI SaaS with Codex in the VS Code terminal

Use this guide once per product. Start with a **separate product folder**, turn your idea into an implementation plan (PRP), then let Codex work through the plan with the applicable agents and skills. The Python planner tracks work locally. Codex writes and tests the application.

**Already set up your product folder?** [Start with one command](#start-with-one-command) to have Codex read the master prompt and ask for your idea.

**Where to paste each block**

- **PowerShell** means VS Code → Terminal → New Terminal → PowerShell. Open a second terminal in the product folder for shell commands while Codex is running.
- **Codex** means the interactive prompt after starting `codex`. Paste one prompt at a time and review the answer. Replace text in square brackets with your decisions.
- **Example** means a reference you can adapt. KnowledgeAI, the sample product, answers questions about private team documents in English and Tamil.

[Start a new product](#2-create-a-separate-product-folder) · [Configure the product](#5-describe-your-product) · [Check MCP routing](#8-preview-tool-selection) · [Start building](#9-start-the-build) · [Resume](#11-resume-an-interrupted-build) · [Verify](#12-verify-the-product) · [Agent and tool reference](#agent-and-tool-reference)

## 1. Check your terminal

Open the existing **AI-SaaS-Product-Builder** template folder in VS Code. From its root, run these checks in **PowerShell**.

```powershell
Get-Location
git status --short --branch
git --version
python --version
node --version
npm.cmd --version
codex.cmd --version
```

Use Python 3.11 or newer. The planner uses only the Python standard library. Node and npm are useful for the web profile and an npm installation of Codex. If your Python launcher is `py`, check `py -3 --version` and substitute `py -3` for `python` below.

If you already have the Codex CLI, skip installation. If you only installed the VS Code extension and have npm, run `npm.cmd install -g @openai/codex`, reopen the terminal and check the version again. This guide uses `codex.cmd` on Windows to avoid PowerShell script execution issues. Use `codex` instead if that is the command your installation provides.

## 2. Create a separate product folder

Choose a new folder name. This **PowerShell** block exports the template's latest **local commit** into a sibling folder, including tracked hidden files. It leaves the template, its Git history and its GitHub remote in place. Uncommitted files and machine credentials are excluded.

```powershell
$template = (git rev-parse --show-toplevel)
if ($LASTEXITCODE -ne 0 -or !(Test-Path "$template/scripts/factory.py")) {
    throw "Open the template repository first."
}
if ((Test-Path "$template/project.json") -or (git -C $template status --porcelain)) {
    throw "Use a clean, unconfigured template checkout."
}
$product = Join-Path (Split-Path -Parent $template) "KnowledgeAI"
if (Test-Path -LiteralPath $product) { throw "Choose a new product folder." }
$archive = Join-Path $env:TEMP ("saas-" + [guid]::NewGuid() + ".zip")
git -C $template archive --format=zip --output="$archive" HEAD
if ($LASTEXITCODE -ne 0) { throw "Template export failed." }
Expand-Archive -LiteralPath $archive -DestinationPath $product -ErrorAction Stop
Set-Location -LiteralPath $product -ErrorAction Stop
git init -b main
if ($LASTEXITCODE -ne 0) { throw "Product Git initialization failed." }
git rev-parse --show-toplevel
git remote -v
code .
```

**Check before continuing.** The Git root should end in `KnowledgeAI`. The remote list should be empty. If `code .` is unavailable, use **File → Open Folder** and choose the new folder. The temporary ZIP can be discarded after extraction.

From now on, use the **new VS Code window**. Open a terminal there and check the copy.

```powershell
Get-Location
Get-Item AGENTS.md, INITIAL.md, .claude/commands/setup-project.md, scripts/factory.py
python -m unittest discover -s tests/template -v
```

The template tests should pass. They exercise the framework using temporary fixtures. Product tests come later.

## 3. Start Codex and check the connections

### Start with one command

In **PowerShell**, run this command from the new product folder containing [MASTER-PROMPT.md](MASTER-PROMPT.md).

```powershell
codex.cmd "Read MASTER-PROMPT.md completely. Ask me for my product idea first and wait for my response. Then use my answer as the PRODUCT IDEA and follow all 14 sections of the master prompt, using the applicable agents, skills and MCP tools with their defined approval controls."
```

Complete sign-in if prompted. When Codex asks for your idea, describe the user, the problem and the outcome you want. Codex will guide you through the remaining steps and pause for plan approval. Use the rest of this guide as a reference.

### Start manually

If you prefer to enter each prompt yourself, start here in **PowerShell**.

```powershell
codex.cmd mcp list
codex.cmd
```

Complete sign-in if prompted. Confirm the folder before trusting it. In **Codex**, enter `/status` and then `/mcp` separately. Check which connections expose tools in this session. The [ten-server reference](#mcp-servers) explains what each is for. Keep connection details and credentials out of Git.

**Codex prompt**

```text
Check this workspace without changing anything. Confirm the product root and
Git remote. Read AGENTS.md, rules/engineering.md, rules/release.md, rules/mcp.md
and INITIAL.md. Inspect catalog/agents.json and catalog/mcp.json.
Report which template roles and skill files exist. Compare the ten catalog
servers with tool names visible in this session. Distinguish configured,
available, unavailable and unknown. Do not read customer data, print secrets,
call service actions or start a build.
```

An unavailable service can often be replaced with a local fixture. A configured server alone proves neither access to a particular project nor approval for a call. See the [Codex CLI reference](https://learn.chatgpt.com/docs/developer-commands?surface=cli) for interactive commands.

## 4. Choose a starting point

Pick **one** starter. The setup prompt in step 5 can run the initializer for you. If you prefer to initialize manually, run just the matching command from the table in PowerShell.

| Starter | Best fit | PowerShell |
| --- | --- | --- |
| [knowledge](examples/knowledge.json) | Web app with document retrieval, citations, localization and optional 3D | `python scripts/factory.py init knowledge` |
| [actions](examples/actions.json) | API with tools and approval before consequential actions | `python scripts/factory.py init actions` |
| [basic](examples/basic.json) | Conventional web SaaS without AI | `python scripts/factory.py init basic` |

Initialization creates `project.json` once. Edit an existing manifest in place. To see the knowledge example with synthetic data and no paid model calls, run `python examples/knowledge_demo.py`.

The template's command files live in [.claude/commands](.claude/commands/). In Codex, ask it to **read and follow the file**. Typing `/setup-project` or `/execute-prp` assumes a different host's command registration.

## 5. Describe your product

**Codex prompt** — use this for your own idea.

```text
Follow .claude/commands/setup-project.md for this product.
My idea is [one sentence]. The paying customer is [buyer]. The main user
is [user]. Today they [problem]. A successful session ends when [outcome].
Start from [knowledge, actions or basic]. Preserve any existing answers.

Interview me in short rounds. Recommend a default and explain the trade-offs
for each important decision. Cover markets, languages, modules, permissions,
retention, deletion, approvals, billing, hosting and recovery. For AI, define
allowed inputs, evidence, output format, failure behavior, evaluation,
provider, model, region, step limit and maximum cost per run. Ask which
development integrations and targets are in scope. Never request secrets.

For a web app, show two visual directions before finalizing the design.
Write the agreed brief to INITIAL.md and the matching choices to project.json.
Replace sample assumptions. Resolve contradictions with me before planning.
Run the setup validation and show the resulting paths, diff and open issues.
Stop before implementing the app or calling any external service.
```

**Example** — paste this as your answers if you want to follow KnowledgeAI. Use synthetic documents throughout development.

```text
Build KnowledgeAI, slug knowledge-ai, for small teams in India. Admins
manage workspace membership and documents. Members ask questions and
open cited passages in English or Tamil. Use workspace tenancy and OIDC.
Keep documents for 30 days. Exclude public sharing and autonomous actions.

Use the knowledge starter, fastapi-react-postgres, grounded answers,
postgres-hybrid retrieval and the OpenAI provider. Use local fixtures first.
Leave model and region blank until selected. Limit each answer to 3 steps
and USD 0.05. Plan subscription billing with Stripe in test mode only.
Choose managed hosting as the intended target. Do not provision anything.

Acceptance examples: an authorized member gets a citation to the correct
passage. A member of a different workspace cannot read that passage.
A revoked member loses access. Missing evidence yields an abstention.
On a timeout, offer a retry without double charging. Include English and
Tamil fixtures. Ask me to resolve any missing business or design decisions.
```

## 6. Choose design, technology and tool boundaries

Use this **Codex prompt** during setup or to refine the first draft before approving a plan.

```text
Compare two designs using the same product content. Show the primary
journey on mobile and desktop, including loading, empty, denied and error
states. For one option, use a restrained interface. For the other, propose
motion and a small optional 3D scene on the marketing page. Specify keyboard
behavior, reduced motion, a static fallback, asset licenses, loading budget
and the impact on slower devices. Recommend one and wait for my choice.

Check the chosen stack against catalog/technologies.json and
schemas/project.schema.json. Preserve my decision in INITIAL.md and
project.json. Do not buy assets or generate paid media.
```

| Choice | Available in this template |
| --- | --- |
| Backend | Both candidate profiles use FastAPI, SQLAlchemy, Alembic and PostgreSQL |
| Browser | `fastapi-react-postgres` adds React, TypeScript and Vite with `tailwind-shadcn` or `chakra` |
| API only | `fastapi-api-postgres` uses `none` for UI, motion and scenes |
| Motion | `none`, `css`, `motion`, `gsap`, `rive` or `remotion` |
| 3D | `none`, `react-three-fiber` or `spline`. Select a surface and fallback together. Workspace scenes require `semantic` |
| AI workflow | `none`, `structured`, `grounded`, `actions`, `multimodal` or `multi-agent` |

Next.js and Vue/Django are marked planned. For a technology outside the catalog, use this **optional Codex prompt**.

```text
Follow .claude/commands/review-stack.md for [technology]. Compare support,
current official sources, costs, licensing, compatibility, required adapters
and tests. Report the source dates and any unverified claims. Recommend
whether to extend the template. Do not change the catalog or migrate my app.
```

Set the development scope separately. Choose one option for the top-level `mcp_servers` field in `project.json`.

| Scope | Setting |
| --- | --- |
| Consider all ten, filtered by task and project features | Omit the field |
| Limit the project to selected services | `"mcp_servers": ["github", "playwright"]` |
| Work locally without MCP | `"mcp_servers": []` |

**Codex prompt**

```text
Use [all catalog candidates / only these servers: ... / local only].
Record allowed repositories, test origins, design files, development
projects and excluded data in INITIAL.md. Leave unknown targets out of
scope. Apply the matching mcp_servers setting. Keep customer-facing ai.tools
separate. No paid calls, production access, external writes or deployments
are approved by this selection.
```

## 7. Generate and review the plan

**Codex prompt**

```text
Follow .claude/commands/generate-prp.md using INITIAL.md. Reconcile it with
project.json. Run the planner, read all three generated files and map every
acceptance example to an owner and objective check. Show the run ID, exact
PRP path, ready tasks, dependency groups, skills, MCP candidates, required
gates, costs and unresolved choices. Flag unsupported requirements.
Do not install dependencies, implement features or call live tools yet.
```

**PowerShell** — inspect the results yourself. It is safe to repeat `plan` with unchanged inputs.

```powershell
python scripts/factory.py plan
python scripts/factory.py status
$slug = (Get-Content -Raw project.json | ConvertFrom-Json).slug
Get-Item "PRPs/$slug-prp.md", "PRPs/$slug/tasks.json", "PRPs/$slug/contracts.md"
```

- `PRPs/<slug>-prp.md` summarizes the scope, stack and acceptance criteria.
- `PRPs/<slug>/tasks.json` defines the actual owners, dependencies, paths, skills, tool routes and gates.
- `PRPs/<slug>/contracts.md` lists the decisions the implementation must resolve.

Expect `product` in `ready` on a fresh run. The starter slug is `team-knowledge` until changed. The customized example uses `PRPs/knowledge-ai-prp.md`. Edit the inputs and regenerate to change the plan. Preserve manual changes before replacing generated files. A changed plan can require fresh checkpoints and evidence.

## 8. Preview tool selection

The coordinator matches one objective to one intent, checks live tool availability and applies [the MCP rules](rules/mcp.md). The planner can preview routes offline. It never contacts a server or grants consent.

**PowerShell** — try this while `product` is ready. The second command requires GitHub to be a candidate.

```powershell
python scripts/factory.py mcp product
python scripts/factory.py mcp product issues
```

**Codex prompt** — preview a route without reading issues.

```text
Follow .claude/commands/route-mcp.md and skills/mcp-routing/SKILL.md.
Preview the product task's issues intent. If eligible, discover the current
native tool names. Save only relevant names in .runs/mcp-tools.json and
run the inventory-aware lookup. Show the server, exact tool, scope, status,
required approval and local fallback. If unavailable, explain what is
missing. Do not invent an inventory or call the service.
```

If the coordinator created a fresh inventory, inspect the decision with `python scripts/factory.py mcp product issues --inventory .runs/mcp-tools.json`. A successful lookup means the route was evaluated. Read the returned status.

| Status | Next step |
| --- | --- |
| `check_availability` | Check the tools exposed in this session |
| `scoped_read` | Confirm the specific target and authorized purpose before a necessary, non-billable read |
| `approval_required` | Review the [action preview](templates/mcp-approval.md) and decide on that one action |
| `unavailable` or `missing_quote_tool` | Use a local fallback or report the blocker |
| `task_not_ready`, `release_only` or `build_only` | Follow the graph and the current phase |

Before approving, check the run, task, account, environment, destination, exact arguments, effects, maximum cost and expiry. Decline if the scope is unclear. Approval expires after one use or a material change. Keep host permission prompts enabled. Never put tokens, service responses or reusable approvals in the inventory.

## 9. Start the build

Read the plan before sending this **Codex prompt**. It authorizes delegation for this build. If you prefer one session, replace the delegation paragraph with `Do all roles sequentially in this session. Do not spawn subagents.`

```text
I approve the reviewed plan for this product. Resolve its path from the
current project.json slug. Follow .claude/commands/execute-prp.md and
agents/ORCHESTRATOR.md. Start with status and only work on ready tasks.

I authorize Codex subagents for independent ready tasks with disjoint file
ownership when supported. Otherwise perform the roles sequentially.
Give each worker its role file from catalog/agents.json, linked skills,
allowed paths, acceptance IDs, upstream handoffs and limits. The parent
owns shared files, tool dispatch, approval requests and checkpoints.

Build one working user journey first. Add acceptance and denial tests.
Use synthetic fixtures until a live test is separately authorized. Apply
skills/mcp-routing/SKILL.md before external work. Use the narrowest eligible
tool or a local fallback. Stop for protected actions and unresolved decisions.
Keep working on independent local tasks when one task is blocked.

For each completed task, inspect the diff and tests, write a handoff using
templates/handoff.md, record every actual output and rerun status. Integrate
the application and have QA and security review it independently. Report
what runs locally, what was simulated, defects, blockers and next steps.
Do not push, deploy, purchase anything or modify production.
```

In Codex, `/subagents` lets you inspect active delegated threads. The template's [role files](agents/) and [skills](skills/) are instructions assigned to the work. They do not automatically register 12 native Codex agents or start 12 processes. The product's own `ai.workflow` is a separate choice. See [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) and [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md).

**Example checkpoint** — the parent runs this only when `product` is ready and these exact files exist and represent all its outputs. Substitute actual relative paths. Skip this if Codex already recorded the task.

```powershell
python scripts/factory.py record product reports/product-handoff.md docs/product/scope.md
python scripts/factory.py status
```

For the web example, completing `product` makes `architecture` and `design` ready. A handoff alone cannot complete a task. Checkpoints track the files you record. Review other changes separately.

## 10. Run the app and give feedback

After integration, ask for the actual project commands. The template itself has no application server to start.

**Codex prompt**

```text
Inspect the generated app, dependency locks, migrations and setup scripts.
Write and test a Windows PowerShell quickstart for this project. Include
non-secret environment variable names, local database setup, separate
backend and frontend terminals where applicable, actual URLs, a synthetic
test account or fixture, health checks and shutdown steps. Use disposable
local resources. Ask before any operation that could affect existing data.
Start the local app if possible and tell me exactly what to open and test.
```

For KnowledgeAI, try a question with a known citation. Open the source, switch to a different workspace and repeat. Check a question with no evidence and repeat in Tamil. Test keyboard navigation and reduced motion.

**Codex prompt for a correction**

```text
I tried [steps] at [local URL]. I expected [result], but saw [behavior].
Reproduce it with synthetic data, identify the owning task, add a regression
test and fix it within scope. Recheck affected checkpoints, downstream tasks
and evidence. Report the exact commands and results. Preserve unrelated edits.
```

## 11. Resume an interrupted build

**Optional Claude Code handoff.** If you started through the [terminal session manager](SESSION-GUIDE.md), run `python scripts/session_manager.py resume --edit` in the same product checkout and select your preferred mode again. Use `/status` to review pending work. For an existing standalone Codex chat, follow the steps below.

Reopen the **same product folder**. In **PowerShell**, inspect the local build state and choose the matching Codex conversation.

```powershell
git status --short --branch
python scripts/factory.py resume
codex.cmd resume
```

If the earlier chat is unavailable, start `codex.cmd` and paste the same **Codex prompt**.

```text
Follow .claude/commands/resume-build.md. Read the current inputs, run ID,
task graph, local diff, checkpoints and handoffs. Report done, ready,
pending and stale work. Audit existing outputs before repeating anything.
Refresh tool discovery and discard old approvals. Reconcile prior jobs
and writes by their references. Do not replay them. Continue only ready
work under the same project rules, sequentially unless I authorize delegation.
```

`codex resume` reopens a conversation. `factory.py resume` reports project progress. Git ignores `.runs/`, so a fresh clone needs an audit of existing work. Revalidate before recording new checkpoints.

## 12. Verify the product

**Codex prompt**

```text
Follow .claude/commands/verify.md and rules/release.md. Check status first.
Run actual tests for this revision and every applicable gate. Include
tenant isolation, revoked access, recovery, billing, accessibility and
performance where applicable. For AI, measure quality, abstention, citation
support, latency and cost by language. Separate synthetic and live results.
Perform scoped MCP checks only during eligible ready tasks and with the
required approvals. Report unverified checks and defects to their owners.

After all tasks finish, create one redacted JSON report per required gate
using templates/evidence.json. Include reviewer, revision, environment,
date, measured results and separate supporting artifacts. Record them and
run verify. Show failures, skipped checks and remediation owners. Never
infer a pass from a fixture, an agent summary or a missing report.
```

**PowerShell example** — after the real contracts report and its artifacts exist, the coordinator can record it as shown below. Repeat for each required gate using its own file.

```powershell
python scripts/factory.py evidence reports/contracts.json
python scripts/factory.py verify
```

`verify` checks task records, gate status and file integrity. Actual tests must run separately. Look at `gates_without_current_pass` in `status`. A changed recorded file can invalidate work. Recording a task clears prior gate records, so collect fresh evidence after fixes.

## 13. Save the product in its own GitHub repository

Use a separate, empty **private product repository**. The template's GitHub MCP route is read-only. Review and authorize any Git write separately. Check whether the destination runs CI or deploys on push before publishing.

**PowerShell** — inspect the product checkout first.

```powershell
git rev-parse --show-toplevel
git remote -v
git status --short --untracked-files=all
```

**Codex prompt**

```text
Review the files for a product commit. Check for secrets, customer data,
local MCP inventories, machine-specific settings, large binaries and
unredacted reports. Propose the exact files to stage, a commit message
and the intended product remote. Flag deployment triggers. Stop for review
before staging, committing or pushing.
```

After review, use VS Code **Source Control** to stage only the intended files. Verify the staged content with `git diff --cached --stat`, `git diff --cached --check` and `git diff --cached`. If you want to publish, adapt this **Codex prompt**.

```text
Commit only the reviewed staged files as [commit message] in the product
repository. My empty private product repository is [exact GitHub URL].
Verify that this is the product folder and the remote matches. If origin
is absent, add this URL. Stop on a mismatch or unexpected remote history.
Push main without force and confirm that the local and remote commit IDs
match. Do not push to the template repository or trigger a deployment.
```

## 14. Review release readiness and plan deployment

Before a live release, resolve the actual AI model and permitted region for AI products, select non-local hosting, and confirm budgets and owners. If these choices change the plan, repeat steps 7–12 for the affected work.

**Codex prompt**

```text
Follow .claude/commands/release-check.md for the exact tested revision.
Run python scripts/factory.py release-check. Compare the intended release
with its evidence. Check secrets handling, hosting, model and region,
monitoring, incident contacts, backup restore, rollback, costs and outstanding
human reviews. Give a go/no-go recommendation and list blockers by owner.
Do not deploy, roll back or change any service.
```

A passing readiness check leaves deployment and formal compliance decisions with the responsible people. If you later want a Vercel release and the managed profile applies, use this **separate preview prompt**.

```text
For the verified revision [commit], prepare a deployment proposal for
[Vercel team, project and environment]. Follow .claude/commands/route-mcp.md.
Refresh discovery and preview the platform deploy intent with --release.
Confirm the artifact, target, impact, maximum cost, health checks and
rollback target. Explain where the API and database will run. Show the
action preview and wait for my explicit approval. Do not deploy yet.
```

After reviewing the preview, approve only the exact action you intend. Verify the resulting deployment and health checks. A rollback requires its own review and approval.

## Agent and tool reference

### Roles and skills

The [registry](catalog/agents.json) links each role to its task ID, skills and allowed paths. All 12 roles share [mcp-routing](skills/mcp-routing/SKILL.md). The table lists the other 16 distinct skills. Follow `tasks.json` for execution order.

| Task | Role and responsibility | Other skills |
| --- | --- | --- |
| `product` | [Product](agents/product-agent.md) defines scope and acceptance examples | discovery |
| `architecture` | [Architect](agents/architect-agent.md) defines contracts and boundaries | architecture |
| `design` | [Design](agents/design-agent.md) specifies accessible journeys and visual states | design-system, accessibility |
| `data` | [Database](agents/database-agent.md) owns models and migrations | database |
| `platform` | [Platform](agents/platform-agent.md) prepares infrastructure and CI | deployment, observability |
| `api` | [Backend](agents/backend-agent.md) implements identity, business rules and billing | backend, billing, security-privacy |
| `ai` | [AI](agents/ai-agent.md) implements model behavior, retrieval and limits | ai-runtime, ai-evaluation, security-privacy |
| `web` | [Frontend](agents/frontend-agent.md) implements browser journeys | frontend, accessibility, design-system |
| `creative` | [Motion](agents/motion-agent.md) handles animation, scenes and fallbacks | motion-3d, accessibility |
| `integrate` | [Orchestrator](agents/ORCHESTRATOR.md) coordinates the build and integrates shared files | orchestration, testing, architecture |
| `quality` | [QA](agents/qa-agent.md) checks the integrated product | testing, ai-evaluation, accessibility |
| `review` | [Security](agents/security-agent.md) independently reviews risks | security-privacy, ai-evaluation |

The full KnowledgeAI example can activate every role. An API-only project omits design, web and creative. A web app with no 3D and only CSS motion skips the separate creative task. Disabling AI omits the AI task.

### MCP servers

The [tool catalog](catalog/mcp.json) lists exact native operations and local fallbacks. Each example below shows a task followed by an intent. Use only the routes in the current plan.

| Server | Example | Purpose and limit |
| --- | --- | --- |
| GitHub | `product issues` | Inspect authorized issues and code. Read-only |
| Figma | `web layout` | Read a supplied design node, variables or reference |
| Canva | `design artwork` | Draft a brand asset after reviewing rights and destination |
| Higgsfield | `creative video-quote` then `creative video` | Obtain a current bounded quote and explicit approval before one paid job |
| Blender | `creative scene` | Inspect a trusted isolated scene copy. Review code and file effects before execution. Explicitly opt into a live bridge |
| Composio | `api schema` | Discover an integration with no direct route. Review each downstream action. Never bypass a restriction |
| Supabase | `data migrations` | Inspect metadata read-only. Draft migrations locally |
| Playwright | `quality snapshot` | Review a scoped test origin in a disposable browser using synthetic accounts |
| Sentry | `platform regressions` | Request scoped access to minimal redacted details over a short time range |
| Vercel | `platform deployment` | Inspect managed hosting status. Deploy and rollback need separate release approval |

### Troubleshooting

| Symptom | What to do |
| --- | --- |
| `codex` is missing or PowerShell blocks `codex.ps1` | Try `codex.cmd --version` and reopen the terminal after CLI installation |
| `project.json already exists` | Edit the current manifest. Use a new folder for a different product |
| `Missing or outdated` or `Preserve edits` | Save manual decisions in the inputs, reconcile the generated diff and rerun `plan` |
| No active subagents | Check delegation permission and ready tasks. One session can perform all applicable roles |
| Expected MCP route missing | Check the task ID, feature choices, `mcp_servers` and `/mcp`. Refresh inventory after reconnecting. Use the listed fallback if blocked |
| Release check fails | Inspect `pending`, `gates_without_current_pass`, `missing_live_choices` and hosting. Resolve blockers and retest |

For the next product, return to the clean template and repeat step 2 with a new folder name.
