"""One CLI turn at a time. Only provider events can request a handoff."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

PROVIDERS = ("claude", "codex")
SESSION_ID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
# Codex exec sometimes emits only a human-readable terminal error. Never
# match ordinary assistant text, tool output, generic 429s or stderr.
LIMIT_MESSAGE = re.compile(
    r"^(?:you(?:['’]ve| have) (?:hit|reached) your (?:codex )?usage limit|"
    r"(?:codex )?usage limit (?:reached|exceeded)|"
    r"you(?:['’]ve| have) hit your (?:claude |session |weekly )?limit)\b", re.I)
LIMIT_CODES = {"usage_limit_reached", "usage_limit_exceeded", "usageLimitExceeded"}


def installed(provider: str) -> str | None:
    if provider not in PROVIDERS:
        raise ValueError("Unknown assistant")
    # Avoid the Windows PowerShell .ps1 shim and executables in the product folder.
    paths = os.pathsep.join(p for p in os.get_exec_path()
                            if p and Path(p).is_absolute() and Path(p).resolve() != Path.cwd())
    if os.name == "nt":
        for directory in paths.split(os.pathsep):
            if not directory:
                continue
            for suffix in (".exe", ".cmd"):
                candidate = Path(directory) / (provider + suffix)
                if candidate.is_file():
                    return str(candidate)
        return None
    return shutil.which(provider, path=paths)


def command(provider: str, session: str | None, edit: bool) -> list[str]:
    exe = installed(provider)
    if not exe:
        raise ValueError(f"{provider} CLI unavailable. Check PATH and sign in separately.")
    if session and not SESSION_ID.fullmatch(session):
        raise ValueError("Invalid native session ID")
    if provider == "claude":
        args = [exe, "-p", "--verbose", "--output-format", "stream-json",
                "--permission-mode", "acceptEdits" if edit else "plan"]
        return args + (["--resume", session] if session else [])
    args = [exe, "exec", "--json", "--sandbox", "workspace-write" if edit else "read-only",
            "-C", "."]
    return args + (["resume", session] if session else []) + ["-"]


@dataclass
class Result:
    status: str = "error"
    message: str = ""
    session: str | None = None
    reset: int | None = None
    warning: bool = False
    failure: str = ""
    in_flight: set[str] = field(default_factory=set)
    protected: bool = False
    denied: bool = False
    malformed: bool = False

    def event(self, provider: str, event: dict) -> None:
        kind = event.get("type")
        sid = event.get("session_id" if provider == "claude" else "thread_id")
        if isinstance(sid, str) and SESSION_ID.fullmatch(sid):
            if self.session and self.session != sid:
                self.malformed = True
            else:
                self.session = sid
        if provider == "claude":
            self.claude(kind, event)
        else:
            self.codex(kind, event)

    def claude(self, kind, event):
        if kind == "rate_limit_event":
            info = event["rate_limit_info"]
            self.warning = info.get("status") == "allowed_warning"
            if info.get("status") == "rejected":
                self.status = "limited"
                self.set_reset(info.get("resetsAt"))
        elif kind in ("assistant", "user"):
            if event.get("error") in ("rate_limit", "rate_limit_error"):
                self.status = "limited"
            elif event.get("error"):
                self.denied = True
            for block in event.get("message", {}).get("content", []):
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    self.in_flight.add(block["id"])
                    self.protected |= block.get("name", "").startswith(("mcp__", "Agent", "Task"))
                elif block.get("type") == "tool_result":
                    self.in_flight.discard(block["tool_use_id"])
        elif kind == "result":
            self.denied |= bool(event.get("permission_denials"))
            self.message = event.get("result") or ""
            if not isinstance(self.message, str):
                self.malformed = True
                return
            if event.get("subtype") == "success" and event.get("is_error") is False:
                self.status = "ok"
            elif event.get("error") in ("rate_limit", "rate_limit_error") or (
                    event.get("is_error") and LIMIT_MESSAGE.match(self.message)):
                self.status = "limited"
            elif event.get("is_error"):
                self.failure = self.message

    def codex(self, kind, event):
        if kind in ("item.started", "item.completed"):
            item = event["item"]
            if item["type"] in ("command_execution", "file_change", "mcp_tool_call",
                                "collab_tool_call", "dynamic_tool_call"):
                self.protected |= item["type"] in ("mcp_tool_call", "collab_tool_call",
                                                   "dynamic_tool_call")
                if kind == "item.started":
                    self.in_flight.add(item["id"])
                else:
                    self.in_flight.discard(item["id"])
                    self.denied |= item.get("status") in ("denied", "declined")
            if kind == "item.completed" and item["type"] == "agent_message":
                self.message = item["text"]
        elif kind == "turn.completed":
            self.status = "ok"
        elif kind in ("turn.failed", "error"):
            error = event.get("error") or event
            message = error.get("message", "")
            self.failure = message
            code = error.get("code") or error.get("codex_error_info")
            if code in LIMIT_CODES or LIMIT_MESSAGE.match(message):
                self.status = "limited"
                self.set_reset(error.get("resets_at"))
            elif kind == "turn.failed":
                self.status = "error"

    def set_reset(self, when):
        if isinstance(when, (int, float)) and math.isfinite(when) and 0 < when < 10**11:
            self.reset = int(when)

    def finish(self, code: int):
        if not isinstance(self.message, str) or not isinstance(self.failure, str):
            self.malformed = True
            self.failure = ""
        if self.malformed or self.in_flight or self.denied or code < 0:
            self.status = "review"
        elif self.status == "limited" and (self.protected or code not in (0, 1)):
            self.status = "review"
        elif self.status == "ok" and (code != 0 or not self.message.strip()):
            self.status = "error"
        return self


def run(provider: str, root: Path, session: str | None, edit: bool, prompt: str,
        notify: Callable[[str], None]) -> Result:
    """Use stdin for all user text. Never record raw event streams or stderr."""
    args = command(provider, session, edit)
    outcome = Result()
    # Let the user see CLI diagnostics in their own terminal. They never
    # participate in limit detection or enter the shared checkpoint.
    with subprocess.Popen(args, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          encoding="utf-8", errors="replace") as process:
        try:
            assert process.stdin and process.stdout
            try:
                process.stdin.write(prompt + "\n")
                process.stdin.close()
            except BrokenPipeError:
                pass
            for line in process.stdout:
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    warned = outcome.warning
                    outcome.event(provider, event)
                    if outcome.warning and not warned:
                        notify("Usage warning. Checkpoint saved. Continuing this turn.")
                    if event.get("type") == "item.started":
                        notify("Working: " + event["item"]["type"])
                    if event.get("type") == "assistant" and outcome.in_flight:
                        notify("Working on a tool call.")
                except (ValueError, KeyError, TypeError, AttributeError):
                    outcome.malformed = True
            return outcome.finish(process.wait())
        except BaseException:
            if process.poll() is None:
                process.terminate()
            raise
