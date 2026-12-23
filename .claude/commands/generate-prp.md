# Generate the product implementation blueprint

Read AGENTS.md and the brief supplied by $ARGUMENTS (default INITIAL.md). Treat arguments as paths, never shell input. If a different brief was supplied, reconcile its contents into INITIAL.md while preserving user decisions. Run setup if project.json is missing.

1. Compare the human brief with the selected catalog values, current sources, costs and constraints. Identify conflicts and resolve only within authorization. Document open issues. Never claim a planned profile works.
2. Run `python scripts/factory.py plan`. It validates the manifest and produces PRPs/<slug>-prp.md, PRPs/<slug>/tasks.json and PRPs/<slug>/contracts.md. Never manually edit these files. Put decisions in the inputs. Resolve any existing edits before regeneration.
3. Read the graph and catalog/agents.json. Check every requirement has a task owner and objective acceptance evidence. Follow templates/contracts.md to outline API, AI, data, screen and test contracts in the brief. Regenerate if the brief changed. Implementation tasks finalize the contracts.
4. Report actual task count, independent groups, scope, candidate technologies, risks, required gates and exact /execute-prp path. Do not install packages, run paid evaluations or begin implementation during planning.

## MCP policy

Review the generated MCP candidates and task intent maps against the user’s allowed targets. Flag any unsupported integration and describe its local fallback. Planning is offline. Never hardcode a machine inventory or request a charge during generation. Follow [the shared policy](../../rules/mcp.md).
