"""Bounded processing for a failing review among the 30 live smoke rows (PR #7 investigation).

Deterministic: providers are scripted and a hanging model waits on an Event, never on the network.
"""

import logging
import threading
import time
from pathlib import Path

import httpx
import pytest
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select

from app import db as dbmod
from app.ai.classify import SAFE_REPLY, classify_batch
from app.ai.fixture import _fixture_classify, fixture_insights_model
from app.ai.providers import Provider
from app.ai.runtime import error_code
from app.ai.schemas import ReviewInput
from app.config import Settings
from app.models import ReviewResult
from app.services.processing import process_once
from tests.helpers import start, upload

CSV = (Path(__file__).resolve().parents[2] / "samples" / "unar-live-smoke-30.csv").read_bytes()
FAILING = "cancelled order arrived"  # SM-EN-06
QUICK = Settings(UNAR_AI_BACKOFF_SECONDS=0.05, UNAR_AI_TIMEOUT_SECONDS=0.5, UNAR_AI_MAX_RETRIES=2)
SAFE_ANALYSIS = {"sentiment": "positive", "category": "price", "urgency": "low", "language": "English",
                 "summary": "Customer confirmed that their refund was received.",
                 "suggested_reply": "Thank you for letting us know. Please share your order details with our team."}


class APITimeoutError(Exception):
    """Same class name as the OpenAI SDK's timeout, which is not a Python TimeoutError."""


def scripted(fail) -> Provider:
    def model(prompt):
        if FAILING in prompt.to_string():
            return fail()
        return _fixture_classify(prompt)

    return Provider("openai:scripted", "live", RunnableLambda(model), fixture_insights_model())


def run_two_workers(provider: Provider, settings: Settings) -> float:
    """Two processors at once, as in the PR #6 run (an inline API worker plus a separate worker)."""
    def loop() -> None:
        while process_once(dbmod.session_factory(), settings, provider):
            pass

    started = time.monotonic()
    threads = [threading.Thread(target=loop) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not any(t.is_alive() for t in threads), "a worker did not finish"
    return time.monotonic() - started


def failed_row() -> ReviewResult:
    with dbmod.session_factory()() as db:
        return db.scalars(select(ReviewResult).where(ReviewResult.review_id == "SM-EN-06")).one()


@pytest.mark.parametrize("exc", [APITimeoutError("Request timed out."), httpx.ReadTimeout("read timed out"),
                                 TimeoutError("slow")])
def test_client_library_timeouts_are_classified_as_timeout(exc):
    assert error_code(exc) == "timeout"


def test_a_hanging_review_reaches_a_terminal_timeout_within_its_bound(client_a, caplog):
    gate = threading.Event()
    upload_id = upload(client_a, data=CSV, filename="smoke.csv").json()["id"]
    analysis_id = start(client_a, upload_id).json()["id"]
    with caplog.at_level(logging.WARNING, logger="unar.worker"):
        took = run_two_workers(scripted(lambda: gate.wait(30)), QUICK)
    gate.set()
    row = failed_row()
    assert (row.state, row.last_error, row.attempts) == ("failed", "timeout", 3)
    # 3 attempts x 0.5 s + 0.05 s + 0.1 s backoff, plus generous scheduling slack: bounded, not a lease cycle.
    assert took < 10
    status = client_a.get(f"/api/v1/analyses/{analysis_id}/status").json()
    assert (status["status"], status["done"], status["failed"]) == ("partial", 29, 1)
    assert any("failed: timeout after 3 attempt(s)" in r.getMessage() for r in caplog.records)


def test_an_sdk_timeout_is_recorded_as_timeout_not_provider_error(client_a):
    def fail():
        raise APITimeoutError("Request timed out.")

    start(client_a, upload(client_a, data=CSV, filename="smoke.csv").json()["id"])
    run_two_workers(scripted(fail), QUICK)
    assert (failed_row().state, failed_row().last_error) == ("failed", "timeout")


def test_a_summary_guardrail_violation_is_recorded_as_guardrail(client_a):
    start(client_a, upload(client_a, data=CSV, filename="smoke.csv").json()["id"])
    run_two_workers(scripted(lambda: {**SAFE_ANALYSIS, "summary": "Refund came. Thanks a lot."}), QUICK)
    assert (failed_row().state, failed_row().last_error, failed_row().attempts) == ("failed", "guardrail", 3)


def test_an_unsafe_reply_keeps_the_review_with_the_safe_reply_and_marks_its_provenance(client_a):
    start(client_a, upload(client_a, data=CSV, filename="smoke.csv").json()["id"])
    run_two_workers(scripted(lambda: {**SAFE_ANALYSIS, "suggested_reply": "Your refund has been processed."}),
                    QUICK)
    row = failed_row()
    assert (row.state, row.suggested_reply, row.attempts) == ("done", SAFE_REPLY, 1)


def test_reply_provenance_survives_the_urgency_safety_net():
    analysis = {**SAFE_ANALYSIS, "urgency": "low", "suggested_reply": "We have refunded you in full already."}
    provider = scripted(lambda: analysis)
    # The safety net raises urgency for this text (an ignored allergy instruction); provenance must survive the copy.
    text = f"{FAILING}. I said no cashews because of my son's allergy and the korma was full of them."
    [outcome] = classify_batch([ReviewInput(review_id="R", platform="Google", rating=2, review_text=text)],
                               provider, QUICK)
    assert outcome.ok and outcome.value.urgency == "high"
    assert outcome.value.reply_replaced and outcome.value.suggested_reply == SAFE_REPLY
    assert outcome.elapsed_seconds >= 0


def test_a_model_reply_that_passes_is_not_marked_replaced():
    [outcome] = classify_batch([ReviewInput(review_id="R", platform="Google", rating=4, review_text=FAILING)],
                               scripted(lambda: SAFE_ANALYSIS), QUICK)
    assert outcome.ok and not outcome.value.reply_replaced
