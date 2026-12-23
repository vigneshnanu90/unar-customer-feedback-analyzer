"""Test helpers shared by API tests."""

from langchain_core.runnables import RunnableLambda

from app import db as dbmod
from app.ai.fixture import _fixture_classify, fixture_insights_model
from app.ai.providers import Provider
from app.config import Settings
from app.services.processing import drain, process_once
from app.services.report_jobs import drain_reports
from tests.conftest import sample_bytes

FAST = Settings(UNAR_AI_BACKOFF_SECONDS=0, UNAR_AI_TIMEOUT_SECONDS=0.5)


def upload(client, name: str = "unar-synthetic-20.csv", data: bytes | None = None, filename: str | None = None):
    payload = data if data is not None else sample_bytes(name)
    return client.post("/api/v1/uploads", files={"file": (filename or name, payload, "text/csv")})


def start(client, upload_id: str, key: str | None = None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post("/api/v1/analyses", json={"upload_id": upload_id}, headers=headers)


def new_analysis(client, name: str = "unar-synthetic-20.csv") -> str:
    up = upload(client, name)
    assert up.status_code == 201, up.text
    res = start(client, up.json()["id"])
    assert res.status_code == 202, res.text
    return res.json()["id"]


def run_all(provider: Provider | None = None, settings: Settings = FAST) -> int:
    return drain(dbmod.session_factory(), settings, provider)


def run_batch(provider: Provider | None = None, settings: Settings = FAST) -> bool:
    return process_once(dbmod.session_factory(), settings, provider)


def failing_provider(fail_when, error: BaseException | str = "RATE") -> Provider:
    """Fixture provider that fails (429 / timeout / malformed) for reviews whose text matches `fail_when`."""

    class RateLimited(Exception):
        status_code = 429

    def model(prompt):
        text = prompt.to_string()
        if fail_when(text):
            if error == "RATE":
                raise RateLimited("429 Too Many Requests")
            if error == "SLEEP":
                import time

                time.sleep(2)
            if error == "MALFORMED":
                return {"sentiment": "furious"}
            if isinstance(error, BaseException):
                raise error
        return _fixture_classify(prompt)

    return Provider("fixture", "demo", RunnableLambda(model), fixture_insights_model())


def run_reports(settings: Settings = FAST) -> int:
    return drain_reports(dbmod.session_factory(), settings)


def ready_report(client, analysis_id: str, week_start: str | None = None, settings: Settings = FAST) -> dict:
    """Request insights (POST), let the worker run the job, then read the report (GET)."""
    params = {"week_start": week_start} if week_start else {}
    queued = client.post(f"/api/v1/analyses/{analysis_id}/report/insights", params=params)
    assert queued.status_code == 202, queued.text
    run_reports(settings)
    return client.get(f"/api/v1/analyses/{analysis_id}/report", params=params).json()
