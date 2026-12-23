import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import factory as f
from scripts import mcp_routes as mcp


class RoutingTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.p = f.read(f.HOME / "examples/knowledge.json")
        self.p["hosting"] = "managed"
        self.registry = f.read(f.HOME / "catalog/agents.json")
        self.catalog = mcp.catalog()
        self.inventory = {}
        for route in self.catalog["routes"].values():
            self.inventory.setdefault(route["server"], []).append(route["tool"])

    def plan(self):
        f.write(self.root / "project.json", f.encode(self.p))
        f.write(self.root / "INITIAL.md", "Synthetic product")
        f.run(self.root, "plan")
        return f.read(self.root / "PRPs" / self.p["slug"] / "tasks.json")["tasks"]

    def lookup(self, task, intent, inventory=None, release=False):
        path = None
        if inventory is not None:
            path = ".runs/mcp-tools.json"
            f.write(self.root / path, f.encode(inventory))
        result = json.loads(f.route_mcp(self.root, task, intent, path, release))
        return result["routes"][intent]["status"]

    def test_every_role_and_catalog_entry_has_a_route(self):
        jobs = self.plan()
        intents = set()
        for role, spec in self.registry.items():
            self.assertIn("mcp-routing", spec["skills"])
            wrapper = (f.HOME / ".claude/agents" / (role + ".md")).read_text(encoding="utf8")
            self.assertIn("mcp-routing", wrapper)
            self.assertNotIn("mcp__", spec["tools"])
            routes = jobs[spec["task"]]["mcp"]
            self.assertTrue(routes)
            self.assertEqual(set(routes), set(spec["mcp_intents"]))
            intents.update(routes)
        self.assertEqual(intents, set(self.catalog["routes"]))
        enum = f.read(f.HOME / "schemas/project.schema.json")["properties"]["mcp_servers"]["items"]["enum"]
        self.assertEqual(set(enum), set(self.inventory))
        self.assertEqual(len(enum), 10)

    def test_optional_project_scope_and_no_implicit_approval(self):
        self.p["mcp_servers"] = ["github"]
        jobs = self.plan()
        self.assertEqual(list(jobs["product"]["mcp"]), ["issues"])
        self.assertFalse(jobs["design"]["mcp"])
        self.p["mcp_servers"] = []
        self.assertFalse(any(j["mcp"] for j in self.plan().values()))
        for bad in (["unknown"], ["github", "github"], True):
            with self.assertRaises(ValueError):
                f.check({**self.p, "mcp_servers": bad})
        with self.assertRaises(ValueError):
            f.check({**self.p, "mcp_approved": True})

    def test_features_filter_eligibility(self):
        self.p = f.read(f.HOME / "examples/actions.json")
        jobs = self.plan()
        servers = {r["server"] for j in jobs.values() for r in j["mcp"].values()}
        self.assertTrue(servers.isdisjoint({"figma", "canva", "playwright", "blender", "higgsfield", "vercel"}))
        self.assertNotIn("creative", jobs)
        with self.assertRaises(ValueError):
            f.route_mcp(self.root, "web")
        self.p["ai"]["workflow"] = "multimodal"
        self.assertIn("video", self.plan()["ai"]["mcp"])

    def test_role_scope_no_cross_service_fallback(self):
        self.plan()
        with self.assertRaises(ValueError):
            self.lookup("product", "deploy", self.inventory)
        with self.assertRaises(ValueError):
            self.lookup("data", "execute_sql", self.inventory)
        self.assertEqual(self.lookup("architecture", "tables", self.inventory), "task_not_ready")
        self.assertEqual(self.lookup("product", "issues"), "check_availability")
        self.assertEqual(self.lookup("product", "issues", {"composio": ["list_issues"]}), "unavailable")
        self.assertEqual(self.lookup("product", "issues", {"github": ["list_issues_v2"]}), "unavailable")
        self.assertEqual(self.lookup("product", "issues", self.inventory), "scoped_read")
        self.p["data_class"] = "confidential"
        self.plan()
        self.assertEqual(self.lookup("product", "issues", self.inventory), "approval_required")

    def test_no_automatic_write_or_costly_call(self):
        for job in self.plan().values():
            decisions = mcp.decide(job["mcp"], self.inventory, restricted=False, ready=True, release=False)
            for intent, item in decisions.items():
                if item["server"] in {"github", "supabase"}:
                    self.assertEqual(item["control"], "read")
                if item["control"] == "read":
                    self.assertEqual(item["status"], "scoped_read")
                elif item["control"] == "release":
                    self.assertEqual(item["status"], "release_only")
                else:
                    self.assertEqual(item["status"], "approval_required", intent)

    def test_generation_requires_estimate_and_decision(self):
        routes = self.plan()["creative"]["mcp"]
        decisions = mcp.decide(routes, {"higgsfield": ["generate_video"]},
                               restricted=False, ready=True, release=False)
        self.assertEqual(decisions["video"]["status"], "missing_quote_tool")
        self.assertEqual(decisions["video-quote"]["status"], "unavailable")
        self.assertTrue(decisions["video"]["fallback"])

    def test_inventory_and_stale_plan(self):
        self.plan()
        for wrong in ("github", {"github": "list_issues"}, {"github": [True]}):
            with self.assertRaises(ValueError):
                self.lookup("product", "issues", wrong)
        with self.assertRaisesRegex(ValueError, "redacted JSON"):
            f.route_mcp(self.root, "product", inventory="project.json")
        f.write(self.root / "INITIAL.md", "Changed")
        with self.assertRaisesRegex(ValueError, "outdated"):
            self.lookup("product", "issues", self.inventory)

    def test_release_requires_evidence_and_still_prompts(self):
        self.plan()
        with self.assertRaises(ValueError):
            self.lookup("platform", "deploy", self.inventory, release=True)
        with patch.object(f, "run", return_value='{"run":"verified","ready":[]}') as check:
            self.assertEqual(self.lookup("platform", "deploy", self.inventory, release=True),
                             "approval_required")
            check.assert_called_once_with(self.root.resolve(), "release-check")
            with self.assertRaises(ValueError):
                self.lookup("review", "deploy", self.inventory, release=True)

    def test_misclassified_sensitive_route_fails_closed(self):
        self.catalog["routes"]["deploy"]["control"] = "read"
        with patch.object(mcp, "CATALOG", self.root / "catalog.json"):
            f.write(mcp.CATALOG, f.encode(self.catalog))
            with self.assertRaisesRegex(ValueError, "Unreviewed read"):
                self.plan()
