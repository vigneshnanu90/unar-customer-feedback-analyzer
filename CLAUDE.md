# Claude Code project entry point

@AGENTS.md

Use the shared rules above for every project. Claude-specific roles live under `.claude/agents/` and reference the canonical role documents under `agents/`. The main session schedules work. Read the relevant skill files explicitly.

Start with `/setup-project`, then `/generate-prp INITIAL.md` and `/execute-prp PRPs/<slug>-prp.md`. For interrupted builds use `/resume-build`. Use `/verify` and `/release-check` for evidence review. Never regenerate this policy file during product setup.

For optional switching between Claude Code and Codex see the [session guide](SESSION-GUIDE.md). Only the user selects that mode. Never start another assistant to handle a failed operation.

Use `/route-mcp` for development tool decisions. Claude's available connections may differ from Codex. The parent discovers native tools and executes scoped calls for workers. Preserve the restricted wrapper permissions. Follow `rules/mcp.md` even if a tool can be reached through another channel.
