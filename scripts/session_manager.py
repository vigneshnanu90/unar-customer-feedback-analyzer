"""Opt-in terminal for one project, with optional Claude Code / Codex handoff."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

if __package__:
    from . import session_providers as cli, session_state as memory
else:
    import session_providers as cli
    import session_state as memory

ROOT = Path(__file__).resolve().parents[1]
HELP = """Enter a task or reply. /idea starts discovery. /status shows the latest checkpoint.
/retry revisits interrupted work. /note TEXT replaces the handoff note.
/switch selects the other assistant in automatic mode. /fresh detaches its saved CLI thread.
/discard drops a pending request. /pause saves and exits. /help shows commands."""


def other(provider):
    return "claude" if provider == "codex" else "codex"


def usage(state, provider):
    limits = state["limits"]
    if provider not in limits:
        return "no recorded limit"
    reset = limits[provider]
    if not reset:
        return "limited, reset unknown"
    return ("limited until " if reset > time.time() else "reset time passed ") + time.ctime(reset)


def status(state):
    for provider in cli.PROVIDERS:
        available = "installed" if cli.installed(provider) else "missing"
        print(f"{provider}: {available}, {usage(state, provider) if state else 'usage unknown'}")
    if state:
        print(f"Session {state['id']} | {state['status']} | last assistant: {state['active']}"
              f" | handoffs: {state['switches']} | saved {time.ctime(state['updated'])}")
        if state["workspace"].get("planner"):
            print("Last planner snapshot:", state["workspace"]["planner"])
        if state["pending"]:
            print("Unfinished request:", memory.clean(state["pending"])[:240])
    else:
        print("No local session. Existing template commands still work.")


def select(provider, auto):
    available = [p for p in cli.PROVIDERS if cli.installed(p)]
    if not available:
        raise ValueError("No Claude Code or Codex CLI found. Install one or use the offline planner.")
    if provider is None:
        options = [(p, False) for p in available] if not auto else []
        if len(available) == 2:
            options += [(p, True) for p in available]
        if not options:
            raise ValueError("Automatic mode requires both CLIs. Omit --auto for single mode.")
        for i, (name, switch) in enumerate(options, 1):
            print(f"{i}. {name} only" if not switch else f"{i}. Automatic: {name} first, then {other(name)}")
        choice = input("Choose a number (Enter cancels): ").strip()
        if not choice:
            return None
        if choice not in {str(i + 1) for i in range(len(options))}:
            raise ValueError("Unknown selection. No assistant started.")
        provider, auto = options[int(choice) - 1]
    if provider not in available:
        raise ValueError(f"{provider} is missing. Choose an installed CLI.")
    if auto and len(available) != 2:
        raise ValueError("Automatic mode requires both CLIs. Omit --auto for single mode.")
    return provider, auto


class Manager:
    def __init__(self, root, state, provider, auto=False, edit=False, wait_minutes=0):
        self.root = root
        self.state = state
        self.provider = provider
        self.auto = auto
        self.edit = edit
        self.wait_seconds = wait_minutes * 60

    def checkpoint(self, phase):
        self.state["status"] = phase
        self.state["workspace"] = memory.snapshot(self.root)
        memory.save(self.root, self.state)

    def turn(self, request):
        state = self.state
        recovery = bool(state["pending"])
        if request:
            if len(request) > 12000 or memory.SECRETS.search(request):
                print("Shorten or redact this request before submitting it.")
                return
            if recovery:
                print("Unfinished request. Use /retry after review, or /discard to clear it.")
                return
            state["pending"] = memory.clean(request)
            if not state["goal"]:
                state["goal"] = state["pending"][:2000]
        if not state["pending"]:
            print("Nothing to resume. Enter your next task.")
            return
        tried = set()
        choices = [self.provider, other(self.provider)] if self.auto else [self.provider]
        limits = state["limits"]
        waited = False
        while True:
            if memory.branch(self.root) != state["branch"]:
                raise ValueError("Branch changed. Return to the session branch before continuing.")
            now = time.time()
            for name, reset in list(limits.items()):
                if reset and reset <= now:
                    del limits[name]
            target = next((p for p in choices if p not in tried and p not in limits), None)
            if not target:
                self.checkpoint("limited")
                resets = [limits[p] for p in choices if limits.get(p)]
                delay = min(resets) - now + 1 if resets else 0
                if not waited and 0 < delay <= self.wait_seconds:
                    print(f"Waiting {int(delay)}s for a reported reset. Ctrl+C pauses.")
                    time.sleep(delay)
                    waited = True
                    tried.clear()
                    continue
                print("Paused. Check /status and use /retry when ready. No further attempts.")
                return
            if state["active"] and state["active"] != target:
                state["switches"] += 1
                print(f"Handoff: {state['active']} -> {target}. Checking saved work first.")
            self.provider = state["active"] = target
            tried.add(target)
            self.checkpoint("interrupted")
            prompt = memory.context(state, recovery, self.edit)
            print(f"[{target}] working...", flush=True)
            result = cli.run(target, self.root, state["native"].get(target), self.edit, prompt, print)
            if result.session and not result.malformed:
                state["native"][target] = result.session
            if result.status == "ok":
                reply = memory.clean(result.message)
                print(f"\n{target}> {reply}\n")
                state["history"].append({"assistant": target, "request": state["pending"][:1800],
                                         "reply": reply[-3000:]})
                state["history"] = state["history"][-6:]
                state["pending"] = ""
                self.checkpoint("ready")
                return
            if result.status != "limited":
                self.checkpoint(result.status)
                if result.message and result.status == "review":
                    print(memory.clean(result.message))
                if result.failure:
                    print(memory.clean(result.failure)[:450])
                print("Paused. Check permissions, sign-in, CLI errors and unfinished operations."
                      " No automatic retry or handoff.")
                return
            limits[target] = result.reset
            self.checkpoint("limited")
            print(f"[{target}] {usage(state, target)}.")
            recovery = True

    def chat(self):
        print(HELP)
        while True:
            line = input(f"you [{self.provider}]> ").strip()
            if not line:
                continue
            if line in ("/pause", "/exit", "/quit"):
                return
            if line in ("/status", "/usage"):
                status(self.state)
            elif line == "/switch":
                if not self.auto:
                    print("Single mode. Resume with a different --provider to switch.")
                else:
                    self.provider = other(self.provider)
                    print("Selected", self.provider, "for the next request.")
            elif line == "/fresh":
                self.state["native"].pop(self.provider, None)
                memory.save(self.root, self.state)
                print("Detached the selected native thread. Local context retained.")
            elif line == "/discard":
                if not self.state["history"]:
                    self.state["goal"] = ""
                self.state["pending"] = ""
                self.checkpoint("ready")
                print("Cleared the pending request. Files were left in place.")
            elif line == "/retry":
                if self.state["pending"]:
                    self.state["limits"].pop(self.provider, None)
                    if self.auto and self.state["limits"].get(other(self.provider)) is None:
                        self.state["limits"].pop(other(self.provider), None)
                self.turn("")
            elif line.startswith("/note "):
                self.state["notes"] = memory.clean(line[6:])[:2000]
                self.checkpoint(self.state["status"])
            elif line == "/idea":
                self.turn("Read MASTER-PROMPT.md. Ask for my product idea first, then follow its "
                          "workflow. Wait for my approval of the plan before building.")
            elif line.startswith("/"):
                print(HELP)
            else:
                self.turn(line)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "resume", "status", "usage"))
    parser.add_argument("--provider", choices=cli.PROVIDERS, help="Start with this CLI only unless --auto")
    parser.add_argument("--auto", action="store_true", help="Allow handoffs between both providers")
    parser.add_argument("--edit", action="store_true", help="Allow workspace edits for this invocation")
    parser.add_argument("--wait-minutes", type=int, default=0, help="Wait once for a known reset, at most N minutes")
    args = parser.parse_args(argv)
    if not 0 <= args.wait_minutes <= 1440:
        parser.error("--wait-minutes must be between 0 and 1440")
    try:
        if args.action in ("status", "usage"):
            status(memory.load(ROOT))
            return 0
        print("Use only a trusted checkout. Local state includes requests and recent replies."
              "\nAutomatic mode shares this context and workspace access with BOTH providers."
              "\nYour existing CLI sign-ins, permissions and billing apply.")
        selected = select(args.provider, args.auto)
        if not selected:
            return 0
        provider, auto = selected
        print("Automatic switching ON." if auto else "Single assistant. Automatic switching OFF.")
        print("Local edits enabled." if args.edit else "Review mode. Launch with --edit for local implementation.")
        with memory.exclusive(ROOT):
            state = memory.load(ROOT)
            if state is None:
                if args.action == "resume":
                    raise ValueError("No saved session. Use start first.")
                state = memory.new(ROOT)
                memory.save(ROOT, state)
            elif state["branch"] != memory.branch(ROOT):
                raise ValueError("Return to the original branch or use a separate checkout.")
            else:
                status(state)
                if state["pending"]:
                    print("Check for running operations and inspect edits before /retry.")
            Manager(ROOT, state, provider, auto, args.edit, args.wait_minutes).chat()
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\nPaused. Verify outstanding processes before resuming.")
        return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print(f"Session paused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
