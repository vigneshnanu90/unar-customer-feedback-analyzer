"""Offline project planner and evidence tracker. No network or shell execution."""
import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

if __package__:
    from . import mcp_routes
else:
    import mcp_routes

HOME = Path(__file__).resolve().parents[1]
EXAMPLES = ("basic", "knowledge", "actions")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def encode(value):
    return json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def digest(value):
    return hashlib.sha256(value).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)
    tmp.replace(path)


def validate(value, spec, key="project"):
    """Validate the small set of keywords used by the bundled schemas."""
    types = {"object": (dict,), "array": (list,), "integer": (int,),
             "number": (int, float), "string": (str,), "boolean": (bool,)}
    require(type(value) in types[spec["type"]], f"{key} must be {spec['type']}")
    if "const" in spec:
        require(value == spec["const"], f"{key} must equal {spec['const']}")
    if "enum" in spec:
        require(value in spec["enum"], f"{key} must be one of {spec['enum']}")
    if isinstance(value, dict):
        fields = spec["properties"]
        invalid = (set(spec["required"]) - value.keys()) | (value.keys() - fields.keys())
        require(not invalid, f"{key} missing or unexpected fields {sorted(invalid)}")
        for name, item in value.items():
            validate(item, fields[name], key + "." + name)
    elif isinstance(value, list):
        require(len(value) >= spec.get("minItems", 0), f"{key} needs entries")
        for item in value:
            validate(item, spec["items"], key)
        require(len(value) == len(set(value)), f"{key} contains duplicates")
    elif isinstance(value, str):
        require(len(value.strip()) >= spec.get("minLength", 0), f"{key} is empty")
        require(value.isprintable(), f"{key} contains control characters")
        if "pattern" in spec:
            require(re.fullmatch(spec["pattern"], value), f"Invalid {key}")
    elif type(value) in (int, float):
        require(math.isfinite(value) and value >= spec.get("minimum", 0), f"Invalid {key}")


def check(p):
    validate(p, read(HOME / "schemas/project.schema.json"))
    require(p["slug"] not in {"con", "prn", "aux", "nul", "com0", "lpt0"}
            and not re.fullmatch(r"(com|lpt)[1-9]", p["slug"]), "Reserved project name")
    catalog = read(HOME / "catalog/technologies.json")
    profile = catalog["profiles"].get(p["profile"])
    require(profile and profile["status"] in ("candidate", "supported"),
            "Unknown or planned profile. Select a candidate or supported profile.")
    ai, ui = p["ai"], p["design"]
    for key, options in catalog["options"].items():
        require(ai.get(key, p.get(key)) in options, f"{key} must be one of {options}")
    for key in ("ui", "motion", "scene"):
        require(ui[key] in profile[key], f"Incompatible {key} for {p['profile']}. Choose {profile[key]}")
    require(ui["ui"] == "none" or p["auth"] != "service", "Browser profiles need session or oidc")
    scene = ui["scene"] != "none"
    require(scene == (ui["surface"] != "none") == (ui["fallback"] != "none"),
            "Select a scene, surface and accessible fallback together")
    if ui["surface"] in ("workspace", "both"):
        require(ui["fallback"] == "semantic", "Workspace scenes need a semantic fallback")
    if ai["workflow"] == "none":
        require(ai["provider"] == ai["retrieval"] == "none" and not any(
            ai[k] for k in ("model", "region", "max_steps", "max_cost_usd", "tools", "approval")),
            "Remove provider, tools, retrieval and limits when AI is disabled")
    else:
        require(ai["provider"] != "none" and ai["max_steps"] and ai["max_cost_usd"],
                "AI needs a provider, positive step limit and USD cap")
        require(ai["workflow"] != "grounded" or ai["retrieval"] != "none",
                "Grounded answers need retrieval")
        require(ai["workflow"] != "actions" or ai["tools"], "Actions need named tools")
        require(not ai["tools"] or ai["approval"], "Tools require explicit approval policy")
    require(p["billing"] != "none" or p["payments"] == "none", "Payments need billing")
    require(p["billing"] != "subscription" or p["payments"] != "none",
            "Subscription billing needs a payment adapter")
    return profile


def graph(p):
    tasks = {"product": [], "architecture": ["product"], "data": ["architecture"],
             "platform": ["architecture"], "api": ["data"]}
    build = ["api", "platform"]
    gates = ["contracts", "isolation", "security", "privacy", "recovery", "ci", "market"]
    ui, ai = p["design"], p["ai"]
    if ai["workflow"] != "none":
        tasks["ai"] = ["data"]
        build.append("ai")
        gates.extend(["ai-evaluation", "cost"])
        if ai["retrieval"] != "none":
            gates.append("retrieval")
        if ai["tools"]:
            gates.append("approval")
    if ui["ui"] != "none":
        tasks["design"] = ["product"]
        tasks["web"] = ["design", "architecture"]
        build.append("web")
        gates.extend(["accessibility", "performance", "visual"])
        if ui["scene"] != "none" or ui["motion"] not in ("none", "css"):
            tasks["creative"] = ["design", "architecture"]
            build.append("creative")
            gates.append("creative-fallback")
    if p["billing"] != "none":
        gates.append("billing")
    if len(p["locales"]) > 1:
        gates.append("localization")
    tasks.update(integrate=build, quality=["integrate"], review=["integrate"])
    return tasks, gates


def contract_draft(p):
    lines = ["# Contract decisions for " + p["slug"], "",
             "Resolve these items in versioned contracts before implementation. "
             "This checklist is generated from the manifest.", "",
             f"Identity uses {p['auth']} with {p['tenancy']} ownership. "
             f"Review {p['data_class']} data and {p['retention_days']}-day retention.", ""]
    for module in p["modules"]:
        lines.extend(["## " + module, "",
                      "- [ ] Specify /api/v1 operations, access rules and public output fields.",
                      "- [ ] Define keys, indexes, migration and retention behavior.",
                      "- [ ] Attach accepted, denied and replay examples.", ""])
    ai, ui = p["ai"], p["design"]
    if ai["workflow"] != "none":
        lines.extend(["## AI workflow", "",
                      f"- [ ] {ai['workflow']} with {ai['provider']}. Record model, region and approved input classes.",
                      f"- [ ] Cap each run at {ai['max_steps']} steps and USD {ai['max_cost_usd']}.",
                      "- [ ] Attach versioned fixtures, output schema, failure paths and thresholds."])
        if ai["retrieval"] != "none":
            lines.append(f"- [ ] Test {ai['retrieval']} for authorization, citation accuracy and abstention.")
        if ai["tools"]:
            lines.append("- [ ] Require expiring approval and replay checks for " + ", ".join(ai["tools"]) + ".")
    if ui["ui"] != "none":
        lines.extend(["", "## Design", "", ui["direction"], "",
                      f"- [ ] Confirm {ui['ui']} tokens, {ui['motion']} motion and accessible states.",
                      "- [ ] Test compact and wide layouts with " + ", ".join(p["locales"]) + "."])
        if ui["scene"] != "none":
            lines.append(f"- [ ] Load {ui['scene']} on {ui['surface']} with {ui['fallback']} fallback.")
    if p["billing"] != "none":
        lines.extend(["", "## Commercial rules", "",
                      f"- [ ] Verify {p['billing']} entitlements and ledger reconciliation."])
    return "\n".join(lines).rstrip() + "\n"


def render(p, brief):
    profile = check(p)
    tasks, gates = graph(p)
    registry = read(HOME / "catalog/agents.json")
    roles = {r["task"]: dict(r, role=name) for name, r in registry.items()}
    jobs = {k: dict(roles[k], depends_on=deps) for k, deps in tasks.items()}
    if "web" not in jobs:
        jobs["integrate"]["paths"] = [s for s in jobs["integrate"]["paths"]
                                     if not s.startswith("frontend/")]
    routing = mcp_routes.catalog()
    policy = {"AGENTS.md", "rules/engineering.md", "rules/release.md",
              "rules/mcp.md", "catalog/mcp.json", "scripts/mcp_routes.py"}
    for job in jobs.values():
        require((HOME / job["file"]).is_file(), f"Missing {job['file']}")
        policy.add(job["file"])
        job["mcp"] = mcp_routes.routes_for(p, job.pop("mcp_intents"), routing)
        for skill in job["skills"]:
            policy.add(f"skills/{skill}/SKILL.md")
    rule_hashes = {name: digest((HOME / name).read_text(encoding="utf-8").encode())
                   for name in sorted(policy)}
    spec = {"project": p, "stack": profile, "tasks": jobs, "gates": gates,
            "instructions_sha256": digest(encode(rule_hashes).encode())}
    slug = p["slug"]
    lines = [f"# Implementation plan for {slug}", "", p["outcome"], "",
             "## Scope and decisions", "", brief.strip(), "", "## Resolved project", "",
             "~~~json", encode(p).rstrip(), "~~~", "", "## Build graph", "",
             "Use the selected stack (" + profile["status"] + ") — " + ", ".join(profile["stack"]),
             "", "MCP candidates require a live tool check and the [approval policy](../rules/mcp.md).",
             "See tasks.json for each intent, exact tool, control and fallback.", "",
             "| Task | Owner | Requires | MCP candidates |", "|---|---|---|---|"]
    for name, job in jobs.items():
        deps = ", ".join(job["depends_on"]) or "Ready"
        names = dict.fromkeys(r["server"] for r in job["mcp"].values())
        tools = ", ".join(names) or "Local only"
        lines.append(f"| {name} | [{job['role']}](../{job['file']}) | {deps} | {tools} |")
    lines.extend(["", "## Acceptance", ""])
    lines.extend(f"- [ ] AC-{i} — {s}" for i, s in enumerate(p["acceptance"], 1))
    lines.extend(["", "## Required evidence", "", ", ".join(gates), "",
                  "Follow the [contract template](../templates/contracts.md) and "
                  "[release policy](../rules/release.md). The task JSON contains scopes and skills.",
                  ""])
    lines.append(f"Review [the generated contract checklist]({slug}/contracts.md).\n")
    return {f"PRPs/{slug}-prp.md": "\n".join(lines), f"PRPs/{slug}/tasks.json": encode(spec),
            f"PRPs/{slug}/contracts.md": contract_draft(p)}



def local(root, name):
    path = (root / name).resolve()
    require(path.is_relative_to(root) and not Path(name).is_absolute(), "Expected a project-relative path")
    return path


def snapshot(root, files):
    require(files, "Evidence files required")
    result = {}
    for name in files:
        path = local(root, name)
        require(path.is_file() and path.stat().st_size > 0, f"Missing or empty file {name}")
        require(not path.name.startswith(".env") and ".runs" not in path.relative_to(root).parts,
                "Use redacted evidence outside .runs and .env files")
        result[name] = digest(path.read_bytes())
    return result


def current(root, record):
    try:
        return bool(record) and snapshot(root, list(record["files"])) == record["files"]
    except (OSError, ValueError):
        return False


def progress(root, jobs, state):
    done, ready = [], []
    for task, deps in jobs.items():
        if all(dep in done for dep in deps):
            if current(root, state["tasks"].get(task)):
                done.append(task)
            else:
                ready.append(task)
    return done, ready


def run(root, action, arg=None, files=None):
    root = root.resolve()
    manifest = local(root, "project.json")
    if action == "init":
        require(not manifest.exists(), "project.json already exists. Edit it in place.")
        if arg is None or arg not in EXAMPLES:
            raise ValueError("Select basic, knowledge or actions")
        example = read(HOME / "examples" / f"{arg}.json")
        check(example)
        write(manifest, encode(example))
        return "Created project.json. Customize it and INITIAL.md before planning."
    p = read(manifest)
    brief = local(root, "INITIAL.md").read_text(encoding="utf-8-sig")
    require(brief.strip(), "Provide a product brief")
    outputs = render(p, brief)
    tasks, gates = graph(p)
    plan_id = digest(encode(outputs).encode())[:16]
    index = local(root, ".runs/" + p["slug"] + "/generated.json")
    if action == "plan":
        previous = read(index) if index.exists() else {}
        for name, content in outputs.items():
            path = local(root, name)
            if path.exists():
                data = path.read_text(encoding="utf-8")
                require(data == content or previous.get(name) == digest(data.encode()),
                        f"Preserve edits in {name} before regenerating. Move decisions to INITIAL.md.")
        for name, content in outputs.items():
            if not local(root, name).exists() or local(root, name).read_text(encoding="utf-8") != content:
                write(local(root, name), content)
        write(index, encode({n: digest(s.encode()) for n, s in outputs.items()}))
        return f"Plan {plan_id} generated under PRPs/ with {len(tasks)} tasks."
    for name, content in outputs.items():
        path = local(root, name)
        require(path.is_file() and path.read_text(encoding="utf-8") == content,
                f"Missing or outdated {name}. Run plan.")
    checkpoint = index.parent / (plan_id + ".json")
    state = read(checkpoint) if checkpoint.exists() else {"tasks": {}, "gates": {}}
    done, ready = progress(root, tasks, state)
    if action == "record":
        require(arg in ready, f"Task is not ready. Available {ready}")
        require(files and len({local(root, f) for f in files}) >= 2,
                "Attach a handoff and at least one distinct deliverable")
        state["tasks"] = {k: state["tasks"][k] for k in done}
        state["tasks"][arg] = {"files": snapshot(root, files)}
        state["gates"] = {}
        write(checkpoint, encode(state))
        done, ready = progress(root, tasks, state)
    if action == "evidence":
        require(len(done) == len(tasks), "Complete tasks before collecting release evidence")
        report = read(local(root, arg))
        validate(report, read(HOME / "schemas/evidence.schema.json"), "evidence")
        gate = report["gate"]
        require(gate in gates and report["status"] in
                ("passed", "failed", "skipped", "blocked"), "Invalid gate or status")
        require(report["artifacts"], "Attach at least one redacted artifact")
        require(all(local(root, name) != local(root, arg) for name in report["artifacts"]),
                "A report cannot serve as its own artifact")
        state["gates"][gate] = {"status": report["status"],
                                "files": snapshot(root, [arg] + report["artifacts"])}
        write(checkpoint, encode(state))
    pending = [k for k in tasks if k not in done]
    missing = [k for k in gates if state["gates"].get(k, {}).get("status") != "passed"
               or not current(root, state["gates"][k])]
    unresolved = []
    if p["ai"]["workflow"] != "none":
        unresolved.extend(k for k in ("model", "region") if not p["ai"][k].strip())
    report = {"run": plan_id, "done": done, "ready": ready, "pending": pending,
              "gates_without_current_pass": missing, "missing_live_choices": unresolved}
    if action in ("verify", "release-check"):
        require(not pending and not missing, encode(report))
        if action == "release-check":
            require(not unresolved and p["hosting"] != "local",
                    "Resolve model, region and non-local hosting before release review")
    return encode(report)


def route_mcp(root: Path, task: str, intent: str | None = None,
              inventory: str | None = None, release: bool = False) -> str:
    root = root.resolve()
    state = json.loads(run(root, "release-check" if release else "status"))
    project = read(root / "project.json")
    plan = read(local(root, f"PRPs/{project['slug']}/tasks.json"))
    require(task in plan["tasks"], "Unknown or inactive task")
    job = plan["tasks"][task]
    routes = job["mcp"]
    if release:
        require(job["role"] == "platform", "Release proposals require the platform role")
    if intent is not None:
        require(intent in routes, "Intent outside task or project scope")
    live = None
    if inventory is not None:
        path = local(root, inventory)
        require(path.is_relative_to(root / ".runs") and path.suffix == ".json",
                "Use a redacted JSON inventory under .runs/")
        live = mcp_routes.inventory_from(read(path))
    results = mcp_routes.decide(
        routes, live, restricted=project["data_class"] in ("confidential", "restricted"),
        ready=release or task in state["ready"], release=release)
    return encode({"run": state["run"], "task": task, "role": job["role"],
                   "routes": results if intent is None else {intent: results[intent]}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("plan", "status", "resume", "verify", "release-check"):
        sub.add_parser(name)
    sub.add_parser("init").add_argument("arg", choices=EXAMPLES)
    record = sub.add_parser("record")
    record.add_argument("arg", help="Ready task ID")
    record.add_argument("files", nargs="+", help="Relative output and handoff paths")
    sub.add_parser("evidence").add_argument("arg", help="Relative path to evidence JSON")
    mcp = sub.add_parser("mcp", help="Preview MCP routing and required approvals without calling tools")
    mcp.add_argument("task", help="Active build task ID")
    mcp.add_argument("intent", nargs="?", help="Optional intent from the task's mcp map")
    mcp.add_argument("--inventory", help="Host-discovered tool names in .runs/*.json")
    mcp.add_argument("--release", action="store_true", help="Check a separate release proposal")
    args = parser.parse_args()
    try:
        if args.action == "mcp":
            print(route_mcp(HOME, args.task, args.intent, args.inventory, args.release))
        else:
            print(run(HOME, args.action, getattr(args, "arg", None), getattr(args, "files", [])))
    except (ValueError, OSError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
