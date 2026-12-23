# Unar (உணர்) • Local build

Open this folder in PowerShell. Run claude for a manual handoff or python scripts/session_manager.py start --provider claude --auto --edit for automatic switching on recognized limits. Automatic mode shares project context with both providers and may switch back. Use one workflow at a time.

## First Claude Code prompt

Build Unar (உணர்) in this checkout. Follow .claude/commands/execute-prp.md for PRPs/unar-prp.md. Read AGENTS.md, CLAUDE.md, INITIAL.md and project.json. Run python scripts/factory.py status and start with the first ready task. Use the existing plan and work through ready tasks in dependency order. Implement and test the local MVP, starting with the smallest working CSV-to-review journey. Use clearly labelled synthetic fixtures and implement both LangChain chains. Keep live inference off. No paid calls, external integrations, push or deploy. After every task record the handoff and real outputs via factory.py record, then check status. Preserve partial work and document blockers. Finish with Windows run commands, tests and outstanding checks.

## Continue in Codex in this same folder

Resume Unar from PRPs/unar-prp.md following .claude/commands/execute-prp.md. Read AGENTS.md, INITIAL.md, project.json and saved handoffs. Run git status --short, inspect changes including untracked files and run python scripts/factory.py status. Verify unfinished changes before continuing the first ready task. Preserve completed work, test and record checkpoints. Keep the same local-only scope. Do not repeat external operations or regenerate the plan.
