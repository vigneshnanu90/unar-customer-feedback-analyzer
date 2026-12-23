import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import factory as f

ROOT = Path(__file__).resolve().parents[2]


class TemplateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.put("INITIAL.md", "# Scope\nA synthetic project")
        self.p = f.read(ROOT / "examples/knowledge.json")

    def put(self, name, content):
        f.write(self.root / name, content)

    def invoke(self, action, *args):
        return f.run(self.root, action, *args)

    def plan(self):
        self.put("project.json", f.encode(self.p))
        self.invoke("plan")
        return self.state()

    def state(self):
        return json.loads(self.invoke("resume"))

    def finish(self, task):
        names = [task + ".md", task + ".txt"]
        for name in names:
            self.put(name, "fixture for " + name)
        self.invoke("record", task, names)

    def complete(self):
        self.plan()
        for task in f.graph(self.p)[0]:
            self.finish(task)

    def gate(self, gate, status="passed"):
        name = gate + ".json"
        self.put("result.log", "synthetic test output")
        self.put(name, f.encode(dict(gate=gate, status=status, reviewer="test",
                                     summary="fixture", artifacts=["result.log"])))
        self.invoke("evidence", name)

    def test_cli_in_clean_checkout(self):
        shutil.copy(ROOT / "AGENTS.md", self.root)
        for folder in ("agents", "skills", "catalog", "schemas", "examples", "scripts", "rules"):
            shutil.copytree(ROOT / folder, self.root / folder)
        for args in (["init", "basic"], ["plan"], ["status"], ["resume"]):
            result = subprocess.run([sys.executable, "scripts/factory.py", *args], cwd=self.root,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["ready"], ["product"])
        self.put(".runs/tools.json", '{"github":["list_issues"]}')
        routing = subprocess.run(
            [sys.executable, "scripts/factory.py", "mcp", "product", "issues",
             "--inventory", ".runs/tools.json"], cwd=self.root, text=True, capture_output=True)
        self.assertEqual(routing.returncode, 0, routing.stderr)
        self.assertEqual(json.loads(routing.stdout)["routes"]["issues"]["status"], "scoped_read")
        with self.assertRaises(ValueError):
            self.invoke("init", "knowledge")

    def test_init_rejects_missing_or_unknown_example(self):
        for name in (None, "unknown", "../basic"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Select basic"):
                self.invoke("init", name)
            self.assertFalse((self.root / "project.json").exists())

    def test_basic_excludes_ai_and_scenes(self):
        self.invoke("init", "basic")
        self.invoke("plan")
        result = self.state()
        self.assertIn("web", result["pending"])
        self.assertNotIn("ai", result["pending"])
        self.assertNotIn("creative", result["pending"])
        self.assertNotIn("ai-evaluation", result["gates_without_current_pass"])

    def test_api_only_has_no_frontend_work(self):
        self.invoke("init", "actions")
        self.invoke("plan")
        plan = f.read(self.root / "PRPs/order-review/tasks.json")
        self.assertNotIn("web", plan["tasks"])
        self.assertNotIn("frontend/", str(plan["tasks"]))
        self.assertIn("approval", plan["gates"])

    def test_optional_tasks_and_contracts(self):
        state = self.plan()
        self.assertEqual(len(state["pending"]), 12)
        self.assertIn("creative-fallback", state["gates_without_current_pass"])
        self.assertIn("retrieval", state["gates_without_current_pass"])
        contract = (self.root / "PRPs/team-knowledge/contracts.md").read_text(encoding="utf8")
        self.assertIn("postgres-hybrid", contract)
        self.assertIn("react-three-fiber", contract)

    def test_incompatible_fails_before_generation(self):
        self.p = f.read(ROOT / "examples/incompatible.json")
        with self.assertRaisesRegex(ValueError, "Incompatible"):
            self.plan()
        self.assertFalse((self.root / "PRPs").exists())
        self.assertFalse((self.root / ".runs").exists())

    def test_reject_invalid_fields_and_limits(self):
        for field, value in [("profile", "nextjs-postgres"), ("slug", "../file"),
                             ("slug", "con"), ("retention_days", True), ("api_key", "test"),
                             ("modules", []), ("locales", ["ta", "ta"])]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                f.check({**self.p, field: value})
        for field, value in [("retrieval", "none"), ("tools", ["write"]),
                             ("max_cost_usd", 0), ("max_steps", -1), ("max_cost_usd", float("nan"))]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                f.check({**self.p, "ai": {**self.p["ai"], field: value}})

    def test_plan_preserves_edits_and_state(self):
        state = self.plan()
        self.finish("product")
        self.invoke("plan")
        self.assertEqual(self.state()["run"], state["run"])
        self.assertEqual(self.state()["done"], ["product"])
        self.put("PRPs/team-knowledge-prp.md", "manual")
        with self.assertRaisesRegex(ValueError, "Preserve edits"):
            self.invoke("plan")
        self.assertEqual((self.root / "PRPs/team-knowledge-prp.md").read_text(), "manual")

    def test_dependency_order_and_input_invalidation(self):
        self.plan()
        with self.assertRaisesRegex(ValueError, "not ready"):
            self.finish("web")
        self.finish("product")
        self.finish("architecture")
        self.finish("design")
        self.finish("web")
        self.put("architecture.txt", "new interface")
        self.assertEqual(self.state()["done"], ["product", "design"])
        self.assertIn("architecture", self.state()["ready"])
        self.assertNotIn("web", self.state()["ready"])
        self.put("INITIAL.md", "# New goals")
        with self.assertRaisesRegex(ValueError, "outdated"):
            self.state()
        self.assertEqual(self.plan()["done"], [])

    def test_record_refuses_unsafe_paths(self):
        self.plan()
        for files in [["INITIAL.md"], ["INITIAL.md", "./INITIAL.md"],
                      ["../outside.txt", "INITIAL.md"], [".env", "INITIAL.md"]]:
            with self.assertRaises(ValueError):
                self.invoke("record", "product", files)

    def test_gate_integrity_and_live_release(self):
        self.p["hosting"] = "managed"
        self.p["ai"].update(model="test-model", region="test-region")
        self.complete()
        with self.assertRaises(ValueError):
            self.invoke("verify")
        for gate in f.graph(self.p)[1]:
            self.gate(gate)
        self.invoke("release-check")
        self.gate("security", "blocked")
        with self.assertRaises(ValueError):
            self.invoke("verify")
        self.gate("security")
        self.put("result.log", "changed")
        with self.assertRaises(ValueError):
            self.invoke("release-check")

    def test_fixture_cannot_claim_live_release(self):
        self.complete()
        for gate in f.graph(self.p)[1]:
            self.gate(gate)
        self.invoke("verify")
        with self.assertRaisesRegex(ValueError, "Resolve model"):
            self.invoke("release-check")

    def test_role_registry(self):
        registry = f.read(ROOT / "catalog/agents.json")
        self.assertEqual(set(f.graph(self.p)[0]), {role["task"] for role in registry.values()})
        for name, role in registry.items():
            wrapper = (ROOT / ".claude/agents" / (name + ".md")).read_text(encoding="utf8")
            self.assertIn("name: " + name + "\n", wrapper)
            self.assertIn("tools: " + role["tools"], wrapper)
            self.assertIn(role["file"], wrapper)
            brief = (ROOT / role["file"]).read_text(encoding="utf8")
            for skill in role["skills"]:
                self.assertIn(skill + "/SKILL.md", brief)
                doc = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf8")
                self.assertTrue(doc.startswith("---\nname: " + skill + "\ndescription: "))

    def test_document_links(self):
        for directory in (".claude", "skills", "agents", "templates", "catalog", "rules", "examples"):
            for page in (ROOT / directory).rglob("*.md"):
                self.check_links(page)
        for page in ("README.md", "AGENTS.md", "CLAUDE.md", "INITIAL.md"):
            self.check_links(ROOT / page)

    def check_links(self, page):
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf8")):
            if not link.startswith(("http", "#")):
                self.assertTrue((page.parent / link.split("#")[0]).exists(), (page, link))
