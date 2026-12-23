# Switching between Claude Code and Codex

This optional terminal manager keeps one local task history for a product. Claude Code and Codex each keep their own native thread. You can keep using the [standard workflow](README.md#start-a-product) without enabling the manager, installing a second CLI or sharing any session data.

## First run in VS Code

1. Open a **trusted product folder** created from this template. Use the same checkout and branch each time. Save your files and stop any other assistants editing that folder.
2. Install Python 3.11+ and the CLIs you want to use. Check each selected CLI in its own terminal and complete sign-in there. The manager uses existing CLI credentials and billing. Check your account and any API key or paid overage settings first.
3. Open **Terminal → New Terminal** at the product root. To allow local implementation, run the following command.

```powershell
python scripts/session_manager.py start --edit
```

4. Choose a numbered option. **Claude only** and **Codex only** send work to just that provider. When both CLIs are installed, the menu also offers **Automatic** with either one first. Press Enter without a selection to cancel. Every launch requires a new choice. With no CLIs installed the offline planner still works.
5. Type `/idea` to use [the master prompt](MASTER-PROMPT.md) for a new product. For an existing product, describe the task you want to continue. Enter one message per line. Wait for the assistant to finish before replying.

For example, if Claude stopped in the middle of a build outside the manager, start with Codex and enter this request.

```text
Continue the existing build. Read the brief and handoffs, inspect the diff, check the planner's ready tasks and verify partially completed changes before continuing. Do not repeat any external operations.
```

The manager can inspect existing files and planner checkpoints through the assistant. It cannot recover an earlier conversation from another extension by itself. Add any missing decisions with `/note`. Only turns started through the manager can switch automatically.

### VS Code tasks

Use **Ctrl+Shift+P → Tasks: Run Task** and choose **AI SaaS: Start or resume (review)**, **AI SaaS: Start or resume (allow local edits)** or **AI SaaS: Session status**. The tasks run Python in the workspace root. They do not run on folder open. If your Python command is `py -3` or `python3`, use that command in the terminal instead.

### Explicit launch options

| Command | Behavior |
| --- | --- |
| `python scripts/session_manager.py start` | Show the provider menu in review mode |
| `python scripts/session_manager.py start --provider claude --edit` | Claude only, even if Codex is installed |
| `python scripts/session_manager.py start --provider codex --edit` | Codex only |
| `python scripts/session_manager.py start --provider claude --auto --edit` | Explicitly allow Claude → Codex and later Codex → Claude |
| `python scripts/session_manager.py resume --provider codex --auto --edit --wait-minutes 15` | Require an existing session, prefer Codex, allow a bounded wait for a reported reset |
| `python scripts/session_manager.py status` | Show CLI discovery and saved status without contacting a provider |
| `python scripts/session_manager.py usage` | Show the same local observations, including reported reset times when available |

Choose automatic mode **only if both providers are allowed to see this project's context**. A provider change can share previously saved requests, replies and work from single-provider mode. Each provider applies its own usage limits, data policies and fees.

## While working

| Manager input | Effect |
| --- | --- |
| `/status` or `/usage` | Show the saved task, last planner state and observed limits |
| `/note Keep the API compatible with v1` | Replace the shared decision note |
| `/switch` | Prefer the other assistant on the next request in automatic mode |
| `/pause` | Exit at a turn boundary. Use `start` or `resume` to reopen |
| `/retry` | After checking outstanding work, revisit the pending request. Explicitly retries the selected provider even if previously limited |
| `/discard` | Clear the pending request without undoing file changes |
| `/fresh` | Detach the selected provider's saved native ID if that thread is unavailable. Local context remains |
| `/help` | List manager commands |

These commands belong to the manager. Use a standalone CLI for interactive provider commands, sign-in and fine-grained approval dialogs.

## What happens at a limit

The manager runs one [Claude print-mode](https://code.claude.com/docs/en/cli-reference) or [Codex exec](https://learn.chatgpt.com/docs/non-interactive-mode) process per turn. It reads JSON events, records the pending task before dispatch and waits for that process to exit before switching. A handoff includes the current goal, recent work, saved decisions, a Git summary and the planner's task status when available. The receiving assistant must check actual files and reconcile unfinished actions. It resumes its own previous thread by ID if available.

- A Claude usage warning alone does not switch. A rejected rate-limit event, a recognized usage-limit error or a matching terminal failure can trigger a handoff. Ordinary assistant output, tool text, generic HTTP 429s and stderr cannot trigger it.
- The manager skips providers with a recorded limit until its reset time. Without a known reset, use `/retry` when ready. `/usage` is **not a live quota or sign-in check**. The CLI may omit reset times or report an unfamiliar error.
- Each eligible provider gets at most one attempt per round. If neither can continue, the manager saves progress and pauses. Optional `--wait-minutes N` allows one extra round after a known reset within N minutes (1–1440). There is no background polling or retry loop.
- On failed sign-in, denied permissions, incomplete tool calls, malformed output or an interrupted protected tool operation, check the terminal and project before retrying. A recorded MCP call during a limited turn also requires review. No automatic switch occurs for these failures.
- If you interrupt a run with Ctrl+C or the terminal closes, inspect running processes, files and external job status before `/retry`. A checkpoint is not a transaction or a guarantee that a command had no side effects. Do not repeat paid jobs, migrations, deployments or other external writes.

## Permissions and local data

By default the manager requests Claude plan mode or the Codex read-only sandbox. `--edit` selects Claude `acceptEdits` or the Codex workspace-write sandbox for this invocation. These are different provider controls. Claude can automatically accept file edits and some local commands in that mode. The manager does not bypass provider restrictions or approve protected tools. It cannot enforce an independent sandbox or display every native permission prompt. If a protected action is necessary, pause and handle it separately under [the approval policy](rules/mcp.md). Recheck MCP availability and authorization after switching.

`.session/state.json` is local, ignored by Git and **unencrypted**. It contains the checkout path, branch, native IDs, pending request, goal, note, up to six recent request/reply excerpts, status and file names. Common secret patterns are filtered on a best-effort basis. Never paste credentials, customer data or private logs. The manager does not save raw event streams or stderr. Native providers may keep their own history.

One manager at a time can write the checkpoint. This lock does not cover independent editors or other assistants. Use a separate checkout per product. To start with no shared history, close the manager and move the entire `.session` directory to a private location outside the repository. This does not erase provider history. Moving or copying a checkpoint to another checkout is unsupported. Existing `.runs/` records remain the source of truth for build progress.
