"""Contract tests: the committed OpenAPI document, the written contract and the generated client stay in step."""

import json
import re
from pathlib import Path

from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
OPENAPI = ROOT / "contracts" / "openapi.json"
CONTRACT_MD = ROOT / "contracts" / "api.md"
CLIENT_SCHEMA = ROOT / "frontend" / "src" / "api" / "schema.ts"


def test_committed_openapi_matches_app():
    committed = json.loads(OPENAPI.read_text(encoding="utf-8"))
    live = json.loads(json.dumps(create_app().openapi(), sort_keys=True))
    assert committed == live, "run: python backend/scripts/export_openapi.py && (cd frontend && npm run gen:api)"


def test_every_documented_endpoint_exists():
    shape = lambda p: re.sub(r"\{[^}]+\}", "{}", p)  # noqa: E731 - parameter names may differ
    paths = {shape(k): v for k, v in create_app().openapi()["paths"].items()}
    documented = set(re.findall(r"`(GET|POST|PATCH|DELETE) (/[^`?\s]+)", CONTRACT_MD.read_text(encoding="utf-8")))
    assert documented, "no endpoints parsed from contracts/api.md"
    for method, path in documented:
        full = shape(path if path.startswith(("/api", "/health")) else f"/api/v1{path}")
        assert full in paths, f"{method} {full} documented but missing"
        assert method.lower() in paths[full], f"{method} {full} documented but method missing"


def test_generated_client_covers_every_path():
    client = CLIENT_SCHEMA.read_text(encoding="utf-8")
    for path in create_app().openapi()["paths"]:
        assert f'"{path}"' in client, f"{path} missing from frontend/src/api/schema.ts; run npm run gen:api"


def test_error_envelope_is_documented_in_schema():
    schemas = create_app().openapi()["components"]["schemas"]
    assert "ErrorBody" in schemas or any("Error" in name for name in schemas)
