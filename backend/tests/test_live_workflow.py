"""The Stage B workflow script (tests/product/live_workflow.py), run offline against the test app.

The fixture provider stands in for the model, so this checks the plumbing and the scoring, not model quality.
No background worker runs in tests, so each status poll first drains the queued work.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "product"))

import eval_gate as gate  # noqa: E402
import live_workflow  # noqa: E402

from tests.helpers import run_all, run_reports  # noqa: E402


class Draining:
    """Wraps the test client: before a status or report poll, run the queued analysis and report jobs."""

    def __init__(self, client):
        self.client = client

    def post(self, *a, **k):
        return self.client.post(*a, **k)

    def get(self, url, *a, **k):
        if url.endswith("/status") or url.endswith("/report"):
            run_all()
            run_reports()
        return self.client.get(url, *a, **k)


def test_the_workflow_scores_the_stored_results_and_checks_report_and_replies(client_a):
    run = live_workflow.run_workflow(Draining(client_a), approved=None, expect_live=False, interval=0)
    assert run["status"]["status"] == "completed" and len(run["results"]) == 30
    names = {c["name"]: c["status"] for c in run["workflow"]}
    assert names["weekly report generated"] == gate.PASS
    assert names["report verified numbers match the stored reviews"] == gate.PASS
    assert names["report cites only reviews from its week"] == gate.PASS
    assert names["every open HIGH complaint is in a theme or the critical-complaints section"] == gate.PASS
    assert all(names[f"{lang} reply drafted on the live provider and passes the guardrails"] == gate.PASS
               for lang in ("English", "Tamil", "Tanglish"))
    assert set(run["refunds"]) == {"SM-EN-06", "SM-TA-06", "SM-TG-06"}
    metrics, verdict, worst = live_workflow.judge(run, live=False, approved=None, ceiling_usd=None)
    assert metrics.submitted == 30 and verdict["categories"][6]["status"] == gate.PASS  # G: application workflow
    assert worst >= 0  # no prices are configured for the fixture provider in tests


def test_the_workflow_refuses_to_upload_when_the_stack_is_not_live(client_a):
    with pytest.raises(SystemExit, match="Refused before upload"):
        live_workflow.run_workflow(Draining(client_a), approved=("openai", "gpt-4o-mini"))


def test_stored_results_keep_their_provenance():
    base = {"mode": "live", "state": "done", "sentiment": "positive", "category": "price", "urgency": "low",
            "language": "English", "summary": "Customer confirmed the refund.", "attempts": 1, "last_error": None,
            "review_id": "R"}
    assert live_workflow.result_for({**base, "suggested_reply": "Thank you, we are glad."}).kind == gate.MODEL
    assert live_workflow.result_for({**base, "suggested_reply": live_workflow.SAFE_REPLY}).kind == gate.SAFE_REPLY_KIND
    assert live_workflow.result_for({**base, "mode": "demo", "suggested_reply": "x"}).kind == gate.FIXTURE
    failed = {**base, "state": "failed", "last_error": "timeout", "attempts": 3, "suggested_reply": None}
    assert live_workflow.result_for(failed).kind == gate.TIMEOUT
    assert live_workflow.result_for({**failed, "last_error": "guardrail"}).kind == gate.REJECTED
