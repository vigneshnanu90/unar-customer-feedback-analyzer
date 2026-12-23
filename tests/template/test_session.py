"""Exercise terminal handoffs locally. Never authenticate or start a real assistant."""
import contextlib
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import session_manager as manager, session_providers as cli, session_state as memory

SID = "12345678-1234-4321-9876-123456789abc"
CID = "aaaaaaaa-1234-4321-9876-123456789abc"


def outcome(provider, *events, code=1):
    result = cli.Result()
    for event in events:
        result.event(provider, event)
    return result.finish(code)


class ProtocolTests(unittest.TestCase):
    def test_cli_arguments(self):
        with patch.object(cli, "installed", return_value="tool"):
            for provider, mode, editable in (("claude", "plan", "acceptEdits"),
                                              ("codex", "read-only", "workspace-write")):
                first = cli.command(provider, None, False)
                self.assertIn(mode, first)
                self.assertNotIn("--last", first)
                resume = cli.command(provider, SID, True)
                self.assertIn(editable, resume)
                self.assertIn(SID, resume)
                self.assertIn("resume" if provider == "codex" else "--resume", resume)
                self.assertFalse(any("dangerously" in arg for arg in resume))
                with self.assertRaises(ValueError):
                    cli.command(provider, "--last", True)

    def test_rejected_warning_and_success(self):
        signal = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed_warning"}}
        result = outcome("claude", signal)
        self.assertTrue(result.warning)
        self.assertNotEqual(result.status, "limited")
        signal["rate_limit_info"] = {"status": "rejected", "resetsAt": 1234567890}
        result = outcome("claude", signal)
        self.assertEqual((result.status, result.reset), ("limited", 1234567890))
        reply = {"type": "result", "subtype": "success", "result": "Usage limit reached",
                 "is_error": False}
        self.assertEqual(outcome("claude", signal, reply, code=0).status, "ok")

    def test_only_provider_limit_failures_switch(self):
        for msg in ("401 unauthorized", "429", "permission denied", "request timed out",
                    "rate limit exceeded", "invalid key", "insufficient quota", "server busy"):
            event = {"type": "turn.failed", "error": {"message": msg}}
            self.assertEqual(outcome("codex", event).status, "error")
        event = {"type": "turn.failed", "error": {"message": "You've hit your usage limit. Try later."}}
        self.assertEqual(outcome("codex", event).status, "limited")
        self.assertEqual(outcome("codex", {"type": "item.completed",
                          "item": {"type": "agent_message", "text": "Usage limit reached"}}).status,
                         "error")

    def test_incomplete_and_protected_tools_pause(self):
        fail = {"type": "turn.failed", "error": {"code": "usage_limit_reached"}}
        start = {"type": "item.started", "item": {"id": "1", "type": "file_change"}}
        end = dict(start, type="item.completed")
        self.assertEqual(outcome("codex", start, fail).status, "review")
        self.assertEqual(outcome("codex", start, end, fail).status, "limited")
        start["item"]["type"] = "mcp_tool_call"
        self.assertEqual(outcome("codex", start, end, fail).status, "review")
        denied = {"type": "result", "permission_denials": [{}], "error": "rate_limit"}
        self.assertEqual(outcome("claude", denied).status, "review")


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.err = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(manager, "ROOT", self.root))
        self.enterContext(patch.object(memory, "git", return_value="main"))
        self.available = self.enterContext(patch.object(cli, "installed", side_effect=lambda p: p))
        self.state = memory.new(self.root)

    def saved(self):
        state = memory.load(self.root)
        assert state is not None
        return state

    def invoke(self, argv, replies=()):
        with patch("builtins.input", side_effect=[*replies, "/pause"]):
            return manager.main(argv)

    def test_status_and_cancel_do_not_initialize(self):
        self.assertEqual(self.invoke(["status"]), 0)
        self.assertEqual(self.invoke(["start"], [""]), 0)
        self.assertFalse((self.root / ".session").exists())

    def test_menu_is_explicit_and_edits_are_independent(self):
        with patch.object(cli, "run", return_value=cli.Result(status="ok", message="ok")) as run:
            self.invoke(["start", "--edit"], ["4", "/note checkpoint", "first", "/switch", "next"])
            self.assertEqual([call.args[0] for call in run.call_args_list], ["codex", "claude"])
            self.assertIn("checkpoint", run.call_args.args[4])
            self.assertTrue(run.call_args.args[4].endswith("next"))
            self.assertTrue(run.call_args.args[3])
            self.invoke(["resume", "--provider", "codex"], ["resume"])
            self.assertFalse(run.call_args.args[3])
        self.assertFalse({"auto", "edit"} & self.saved().keys())

    def test_one_or_zero_installed(self):
        self.available.side_effect = lambda name: name if name == "claude" else None
        self.assertEqual(self.invoke(["start", "--auto", "--provider", "claude"]), 1)
        self.assertFalse((self.root / ".session").exists())
        with patch.object(cli, "run", return_value=cli.Result(status="limited")) as run:
            self.assertEqual(self.invoke(["start"], ["1", "hello"]), 0)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], "claude")
        self.available.side_effect = lambda name: None
        self.assertEqual(self.invoke(["resume"]), 1)

    def test_auto_requires_fresh_selection(self):
        with patch.object(cli, "run", return_value=cli.Result(status="limited")) as run:
            self.assertEqual(self.invoke(["start", "--provider", "codex", "--auto"], ["task"]), 0)
            self.assertEqual([c.args[0] for c in run.call_args_list], ["codex", "claude"])
            self.assertEqual(self.saved()["status"], "limited")
            run.reset_mock()
            self.assertEqual(self.invoke(["resume", "--provider", "codex"], ["/retry"]), 0)
            self.assertEqual(run.call_count, 1)
            self.assertFalse(run.call_args.args[3])

    def test_no_automatic_replay_on_crash_or_denial(self):
        with patch.object(cli, "run", side_effect=KeyboardInterrupt):
            self.assertEqual(self.invoke(["start", "--auto", "--provider", "claude"], ["task"]), 0)
        self.assertEqual(self.saved()["pending"], "task")
        with patch.object(cli, "run", return_value=cli.Result(status="review")) as run:
            self.assertEqual(self.invoke(["resume", "--auto", "--provider", "codex"]), 0)
            run.assert_not_called()
            self.invoke(["resume", "--auto", "--provider", "codex"], ["/retry"])
            self.assertEqual(run.call_count, 1)
            self.assertIn("interrupted request", run.call_args.args[4])

    def test_auth_failure_requires_user_action(self):
        with patch.object(cli, "run", return_value=cli.Result(status="error", failure="Sign in")) as run:
            self.invoke(["start", "--provider", "claude", "--auto"], ["original", "replacement"])
            run.assert_called_once()
            self.assertEqual(self.saved()["pending"], "original")

    def test_wait_is_bounded(self):
        timer = [1000]
        with (patch.object(time, "time", side_effect=lambda: timer[0]),
              patch.object(time, "sleep", side_effect=lambda n: timer.__setitem__(0, timer[0]+n)) as wait,
              patch.object(cli, "run", return_value=cli.Result(status="limited", reset=1010)) as run):
            self.invoke(["start", "--auto", "--provider", "codex", "--wait-minutes", "1"], ["go"])
            wait.assert_called_once()
            self.assertLessEqual(run.call_count, 4)
            self.assertEqual(self.saved()["status"], "limited")

    def test_lock_corruption_and_changed_branch(self):
        with memory.exclusive(self.root):
            with self.assertRaises(ValueError):
                with memory.exclusive(self.root):
                    self.fail("concurrent writer")
            memory.save(self.root, self.state)
        with patch.object(memory, "branch", return_value="different"):
            self.assertEqual(self.invoke(["resume", "--provider", "claude"]), 1)
        path = self.root / ".session/state.json"
        path.write_text("{invalid", encoding="utf8")
        self.assertEqual(self.invoke(["start", "--provider", "claude"]), 1)
        self.assertEqual(path.read_text(), "{invalid")

    def test_checkpoint_uses_actual_planner(self):
        (self.root / "INITIAL.md").write_text("Synthetic fixture", encoding="utf8")
        memory.factory.run(self.root, "init", "basic")
        self.assertIn("stale", memory.snapshot(self.root)["planner"])
        memory.factory.run(self.root, "plan")
        self.assertEqual(memory.snapshot(self.root)["planner"]["ready"], ["product"])

    def test_real_pipes_bidirectional_and_resume(self):
        # Each child is a one-turn Python fixture using the native CLI's JSONL shape.
        stub = self.root / "fixture.py"
        stub.write_text("""
import json, sys
p, sid, step = sys.argv[1:]
prompt = sys.stdin.buffer.read().decode("utf-8")
def emit(**event):
    print(json.dumps(event))
if p == 'claude':
    emit(type='system', subtype='init', session_id=sid)
    if step == '0':
        assert "first request" in prompt
        emit(type='rate_limit_event', rate_limit_info={'status': 'rejected'})
        sys.exit(1)
    assert "second request" in prompt and "first reply" in prompt
    emit(type='result', subtype='success', is_error=False, result='final reply')
else:
    emit(type='thread.started', thread_id=sid)
    if step == '2':
        emit(type='turn.failed', error={'code': 'usage_limit_reached'})
        sys.exit(1)
    assert 'interrupted request' in prompt and 'first request' in prompt
    emit(type='item.completed', item={'type':'agent_message', 'text':'first reply'})
    emit(type='turn.completed')
""", encoding="utf8")
        calls = []

        def command(p, sid, edit):
            calls.append((p, sid))
            self.assertTrue(self.saved()["pending"])
            return [sys.executable, str(stub), p, SID if p == "claude" else CID, str(len(calls)-1)]

        with patch.object(cli, "command", side_effect=command):
            self.invoke(["start", "--provider", "claude", "--auto"], ["first request"])
            state = self.saved()
            self.assertEqual(state["active"], "codex")
            state["limits"]["claude"] = 1
            memory.save(self.root, state)
            self.invoke(["resume", "--provider", "codex", "--auto"], ["second request"])
        self.assertEqual(calls, [("claude", None), ("codex", None), ("codex", CID), ("claude", SID)])
        state = self.saved()
        self.assertEqual(state["switches"], 2)
        self.assertEqual(state["history"][-1]["reply"], "final reply")
        self.assertFalse(state["pending"])

    def test_private_output_and_invalid_session_id(self):
        with patch.object(cli, "run", return_value=cli.Result(status="ok", message="token=example")):
            self.invoke(["start", "--provider", "codex"], ["hello"])
        self.assertNotIn("example", json.dumps(self.saved()))
        self.state["native"]["codex"] = "--last"
        memory.save(self.root, self.state)
        with self.assertRaises(ValueError):
            self.saved()
