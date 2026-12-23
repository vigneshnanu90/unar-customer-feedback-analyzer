"""Shared fixtures. SQLite per test by default; set UNAR_TEST_DATABASE_URL to run on PostgreSQL."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

# Tests never use live AI or the developer's backend/.env (which may hold real keys and live settings).
os.environ["UNAR_AI_PROVIDER"] = "fixture"
os.environ["UNAR_LIVE_AI_ENABLED"] = "false"
for _secret in ("OPENAI_API_KEY", "GOOGLE_API_KEY"):
    os.environ.pop(_secret, None)
os.environ.setdefault("UNAR_AI_BACKOFF_SECONDS", "0")
os.environ.setdefault("UNAR_INLINE_WORKER", "false")

from app.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None

from app import db as dbmod  # noqa: E402
from app.models import Base  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"


@pytest.fixture()
def database_url(tmp_path: Path) -> str:
    return os.environ.get("UNAR_TEST_DATABASE_URL") or f"sqlite:///{(tmp_path / 'unar-test.db').as_posix()}"


@pytest.fixture()
def engine(database_url: str):
    eng = dbmod.configure(database_url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture()
def db(engine) -> Iterator[Session]:
    session = dbmod.session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def app(engine):
    from app.main import create_app

    return create_app()


def _client(app):
    from fastapi.testclient import TestClient

    client = TestClient(app)
    response = client.post("/api/v1/sessions")
    assert response.status_code == 201, response.text
    return client


@pytest.fixture()
def client_a(app):
    """Workspace A member."""
    with _client(app) as c:
        yield c


@pytest.fixture()
def client_b(app):
    """Independent workspace B member."""
    with _client(app) as c:
        yield c


@pytest.fixture()
def anon(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c


def sample_bytes(name: str) -> bytes:
    return (SAMPLES / name).read_bytes()
