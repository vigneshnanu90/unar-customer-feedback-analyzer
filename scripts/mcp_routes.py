"""Offline routing for the build coordinator. Never run a tool or grant consent."""
from __future__ import annotations

import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "catalog/mcp.json"
READ_ONLY = {"github", "supabase"}
CONTROLS = {"read", "inspect", "browser", "interaction", "sensitive",
            "code", "write", "paid", "indirect", "release"}
# Keep the automatic read boundary independent of editable route labels.
READS = {
    "github": {"list_issues", "get_file_contents", "pull_request_read", "get_commit"},
    "supabase": {"list_tables", "list_migrations", "get_advisors", "search_docs"},
    "figma": {"get_design_context", "get_variable_defs", "get_screenshot", "get_motion_context"},
    "canva": {"read-design"},
    "higgsfield": {"estimate_image_cost", "estimate_video_cost", "job_status"},
    "composio": {"COMPOSIO_SEARCH_TOOLS", "COMPOSIO_GET_TOOL_SCHEMAS"},
    "vercel": {"get_deployment", "list_deployments"},
}


def catalog() -> dict:
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    for key, route in data["routes"].items():
        server, tool, control = route["server"], route["tool"], route["control"]
        if server not in data["fallbacks"] or control not in CONTROLS:
            raise ValueError(f"Unknown MCP server or control for {key}")
        if control == "read" and tool not in READS.get(server, set()):
            raise ValueError(f"Unreviewed read tool for {key}")
        if server in READ_ONLY and control != "read":
            raise ValueError(f"Read-only server for {key}")
    return data


def routes_for(project: dict, intents: list[str], data: dict) -> dict:
    design, ai = project["design"], project["ai"]
    web = design["ui"] != "none"
    scene = web and design["scene"] != "none"
    creative = scene or (web and design["motion"] not in ("none", "css"))
    flags = {"base": True, "web": web, "scene": scene, "creative": creative,
             "media": web or ai["workflow"] == "multimodal",
             "managed": project["hosting"] == "managed"}
    allowed = project.get("mcp_servers", list(data["fallbacks"]))
    if set(allowed) - data["fallbacks"].keys():
        raise ValueError("Unknown entry in mcp_servers")
    selected = {}
    for intent in intents:
        route = data["routes"][intent]
        server = route["server"]
        if flags[route["when"]] and server in allowed:
            selected[intent] = {**route, "fallback": data["fallbacks"][server]}
    for intent, route in list(selected.items()):
        if route["control"] == "paid" and intent + "-quote" not in selected:
            raise ValueError(f"Missing cost estimate for {intent}")
    return selected


def inventory_from(value: object) -> dict[str, list[str]]:
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and isinstance(v, list) and all(isinstance(t, str) for t in v)
        for k, v in value.items()
    ):
        raise ValueError("Expected an MCP inventory mapping server names to lists of tool names")
    return value


def decide(routes: dict, inventory: dict | None, *, restricted: bool,
           ready: bool, release: bool) -> dict:
    """Return a decision for each intent. Only exact, live matches can be selected."""
    output = {}
    for intent, route in routes.items():
        server, tool, control = route["server"], route["tool"], route["control"]
        if (control == "release") != release:
            status = "release_only" if control == "release" else "build_only"
        elif not ready:
            status = "task_not_ready"
        elif inventory is None:
            status = "check_availability"
        elif tool not in inventory.get(server, []):
            status = "unavailable"
        elif control == "paid" and routes[intent + "-quote"]["tool"] not in inventory[server]:
            status = "missing_quote_tool"
        elif control == "read" and not restricted:
            status = "scoped_read"
        else:
            status = "approval_required"
        output[intent] = {**route, "status": status}
    return output
