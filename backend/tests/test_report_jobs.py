"""Weekly insights as background jobs: read-only GET, idempotent requests, fencing, retries, invalidation.

All offline: the fixture insights model (wrapped to count calls) or deliberately broken test doubles.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from langchain_core.runnables import RunnableLambda
from sqlalchemy import func, select, update

from app import db as dbmod
from app.ai.fixture import _fixture_insights, fixture_review_model
from app.ai.providers import Provider
from app.models import Analysis, Report, ReviewResult, WorkspaceSession
from app.services import report_jobs
from app.services.report_jobs import MAX_CLAIMS, claim_report, process_report_once, publish_report
from app.services.reports import week_inputs
from tests.helpers import FAST, failing_provider, new_analysis, ready_report, run_all, run_reports
from tests.test_worker_reliability import FakeClock, postgres

WEEK = "2026-12-07"


class Counting:
    """Fixture insights model that counts chunk calls; `fail_on` makes chosen calls return an invalid result."""

    def __init__(self, fail_on: set[int] | None = None, invent_ids: bool = False) -> None:
        self.calls = 0
        self.fail_on = fail_on or set()
        self.invent_ids = invent_ids
        self.lock = threading.Lock()

    def __call__(self, prompt):
        with self.lock:
            self.calls += 1
            n = self.calls
        if n in self.fail_on:
            raise RuntimeError("provider exploded")
        if self.invent_ids:
            return {"complaints": [{"title": "Invented", "explanation": "Cites a review that is not in this week.",
                                    "review_ids": ["NOT-A-REAL-ID"]}], "praises": [], "actions": []}
        return _fixture_insights(prompt)

    def provider(self, mode: str = "demo") -> Provider:
        return Provider("fixture", mode, fixture_review_model(), RunnableLambda(self))


@pytest.fixture()
def counting(monkeypatch):
    model = Counting()
    monkeypatch.setattr(report_jobs, "provider_for", lambda _analysis: model.provider())
    return model


def get_report(client, analysis_id, week=WEEK):
    return client.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": week})


def request(client, analysis_id, week=WEEK):
    return client.post(f"/api/v1/analyses/{analysis_id}/report/insights", params={"week_start": week})


def jobs(db, analysis_id):
    db.expire_all()
    return db.scalars(select(Report).where(Report.analysis_id == analysis_id)).all()


def done_analysis(client, name="unar-synthetic-200.csv") -> str:
    analysis_id = new_analysis(client, name)
    run_all()
    return analysis_id


# --- read-only numbers, request lifecycle ---------------------------------------------------------------------------

def test_numbers_are_available_without_any_model_call(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    for _ in range(3):
        report = get_report(client_a, analysis_id).json()
        assert report["status"] == "not_started" and report["verified"]["analysed"] > 0
        assert report["complaints"] == report["praises"] == report["actions"] == []
    assert counting.calls == 0 and jobs(db, analysis_id) == []  # GET neither calls the model nor queues work

    queued = request(client_a, analysis_id)
    assert queued.status_code == 202
    body = queued.json()
    assert body["status"] == "pending" and body["verified"] == report["verified"]
    assert get_report(client_a, analysis_id).json()["status"] == "pending"
    assert counting.calls == 0
    run_reports()
    ready = get_report(client_a, analysis_id).json()
    assert ready["status"] == "ready" and ready["message"] is None and ready["verified"] == report["verified"]
    assert counting.calls >= 1


def test_repeated_requests_and_refreshes_create_one_job_and_one_generation(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    for _ in range(4):
        assert request(client_a, analysis_id).status_code == 202
        get_report(client_a, analysis_id)
    assert len(jobs(db, analysis_id)) == 1
    assert run_reports() == 1
    calls = counting.calls
    for _ in range(3):  # cached result reused: no new job, no new call
        assert request(client_a, analysis_id).json()["status"] == "ready"
    assert run_reports() == 0 and counting.calls == calls
    assert len(jobs(db, analysis_id)) == 1


def test_each_week_is_its_own_job(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    weeks = [w["week_start"] for w in client_a.get(f"/api/v1/analyses/{analysis_id}/weeks").json()]
    assert len(weeks) == 2
    for week in weeks:
        request(client_a, analysis_id, week)
    assert run_reports() == 2
    reports = [get_report(client_a, analysis_id, w).json() for w in weeks]
    assert [r["status"] for r in reports] == ["ready", "ready"]
    assert reports[0]["verified"] != reports[1]["verified"]
    assert sorted(str(j.week_start) for j in jobs(db, analysis_id)) == sorted(weeks)


def test_empty_week_and_non_monday(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    empty = request(client_a, analysis_id, "2026-01-05")
    assert empty.status_code == 202 and empty.json()["status"] == "insufficient_data"
    assert jobs(db, analysis_id) == []
    bad = request(client_a, analysis_id, "2026-12-09")
    assert bad.status_code == 422 and bad.json()["error"]["details"][0]["code"] == "not_monday"


def test_report_references_only_reviews_of_that_week(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    report = ready_report(client_a, analysis_id, WEEK)
    inputs = week_inputs(db, db.get(Analysis, analysis_id), datetime.fromisoformat(WEEK).date())
    allowed = {i.id for i in inputs.items}
    cited = {rid for t in report["complaints"] + report["praises"] for rid in t["review_ids"]}
    cited |= {rid for a in report["actions"] for rid in a["review_ids"]}
    assert cited and cited <= allowed
    assert len(report["actions"]) == 3  # enough evidence in this week for the full three actions
    neg_neutral = report["verified"]["negative"] + report["verified"]["neutral"]
    for theme in report["complaints"]:
        assert theme["count"] == len(set(theme["review_ids"])) <= neg_neutral


# --- failures and retries -------------------------------------------------------------------------------------------

def test_invented_review_ids_fail_the_job_but_numbers_stay(client_a, db, monkeypatch):
    analysis_id = done_analysis(client_a)
    model = Counting(invent_ids=True)
    monkeypatch.setattr(report_jobs, "provider_for", lambda _a: model.provider())
    report = ready_report(client_a, analysis_id, WEEK)
    assert report["status"] == "ai_unavailable" and report["complaints"] == []
    assert report["verified"]["analysed"] > 0
    assert jobs(db, analysis_id)[0].last_error.startswith("guardrail")


def test_one_failing_chunk_fails_the_job_then_manual_retry_recovers(client_a, db, monkeypatch):
    analysis_id = done_analysis(client_a, "unar-synthetic-500.csv")
    week = client_a.get(f"/api/v1/analyses/{analysis_id}/weeks").json()[0]["week_start"]
    inputs = week_inputs(db, db.get(Analysis, analysis_id), datetime.fromisoformat(week).date())
    assert len(inputs.items) > 80, "need at least two chunks for this test"
    broken = Counting(fail_on={2, 3, 4})  # chunk 2 fails on its first attempt and both retries
    monkeypatch.setattr(report_jobs, "provider_for", lambda _a: broken.provider())
    failed = ready_report(client_a, analysis_id, week)
    assert failed["status"] == "ai_unavailable" and failed["verified"]["analysed"] == len(inputs.items)
    assert run_reports() == 0  # no automatic retry loop

    healthy = Counting()
    monkeypatch.setattr(report_jobs, "provider_for", lambda _a: healthy.provider())
    assert request(client_a, analysis_id, week).json()["status"] == "pending"  # the user's retry
    run_reports()
    assert get_report(client_a, analysis_id, week).json()["status"] == "ready"
    assert len(jobs(db, analysis_id)) == 1


def test_unavailable_provider_fails_cleanly(client_a, db, monkeypatch):
    analysis_id = done_analysis(client_a)
    monkeypatch.setattr(report_jobs, "provider_for", lambda _a: None)  # e.g. live AI switched off since
    assert ready_report(client_a, analysis_id, WEEK)["status"] == "ai_unavailable"
    assert jobs(db, analysis_id)[0].last_error == "provider_unavailable"


def test_live_report_over_the_whole_job_cost_ceiling_is_refused_before_any_call(client_a, db, monkeypatch):
    analysis_id = done_analysis(client_a, "unar-synthetic-500.csv")
    model = Counting()
    monkeypatch.setattr(report_jobs, "provider_for", lambda _a: model.provider(mode="live"))
    priced = FAST.model_copy(update={"ai_input_usd_per_mtok": 0.15, "ai_output_usd_per_mtok": 0.60,
                                     "ai_max_report_cost_usd": 0.001})
    week = client_a.get(f"/api/v1/analyses/{analysis_id}/weeks").json()[0]["week_start"]
    request(client_a, analysis_id, week)
    run_reports(priced)
    assert get_report(client_a, analysis_id, week).json()["status"] == "ai_unavailable"
    assert jobs(db, analysis_id)[0].last_error == "cost_ceiling" and model.calls == 0
    inputs = week_inputs(db, db.get(Analysis, analysis_id), datetime.fromisoformat(week).date())
    one_chunk = report_jobs.report_cost_usd(
        type(inputs)(**{**inputs.__dict__, "items": inputs.items[:80]}), priced)
    assert report_jobs.report_cost_usd(inputs, priced) > one_chunk  # every chunk and attempt is counted


# --- invalidation and stale workers ---------------------------------------------------------------------------------

def test_successful_review_retry_invalidates_cached_insights(client_a, db, counting):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    texts = [r.review_text for r in db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id))]
    run_all(failing_provider(lambda t: texts[0][:25] in t))
    weeks = [w["week_start"] for w in client_a.get(f"/api/v1/analyses/{analysis_id}/weeks").json()]
    before = {w: ready_report(client_a, analysis_id, w) for w in weeks}
    assert all(r["status"] == "ready" for r in before.values())
    fingerprints = {str(j.week_start): j.fingerprint for j in jobs(db, analysis_id)}

    assert client_a.post(f"/api/v1/analyses/{analysis_id}/retry").status_code == 202
    run_all()
    after = {w: get_report(client_a, analysis_id, w).json() for w in weeks}
    changed = [w for w in weeks if after[w]["verified"] != before[w]["verified"]]
    assert changed, "the retried review must land in one of the weeks"
    for w in weeks:
        expected = "not_started" if w in changed else "ready"
        assert after[w]["status"] == expected  # stale prose is never shown as current
    for w in changed:
        request(client_a, analysis_id, w)
    run_reports()
    for w in changed:
        assert get_report(client_a, analysis_id, w).json()["status"] == "ready"
        assert {str(j.week_start): j.fingerprint for j in jobs(db, analysis_id)}[w] != fingerprints[w]


def test_requeue_fences_off_the_obsolete_worker(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    request(client_a, analysis_id)
    job, old_token = claim_report(db, 120)
    inputs = week_inputs(db, db.get(Analysis, analysis_id), job.week_start)
    # Data changes while the old worker runs, and the user asks again: the job is re-queued with a new identity.
    db.execute(update(Report).where(Report.id == job.id).values(fingerprint="0" * 64))
    db.commit()
    assert request(client_a, analysis_id).json()["status"] == "pending"
    from app.ai.runtime import Outcome
    from app.ai.schemas import WeeklyInsights

    assert not publish_report(db, job.id, old_token, inputs, Outcome(WeeklyInsights(), None, 1))
    assert get_report(client_a, analysis_id).json()["status"] == "pending"
    run_reports()
    assert get_report(client_a, analysis_id).json()["status"] == "ready"


def test_interrupted_worker_is_recovered_then_given_up_after_max_claims(client_a, db, counting):
    clock = FakeClock()
    analysis_id = done_analysis(client_a)
    request(client_a, analysis_id)
    for attempt in range(1, MAX_CLAIMS + 1):
        claimed = claim_report(db, 120, clock=clock)  # worker takes the job, then dies
        assert claimed is not None and claimed[0].attempts == attempt
        assert claim_report(db, 120, clock=clock) is None  # live lease: nobody else takes it
        clock.advance(121)
    assert claim_report(db, 120, clock=clock) is None
    job = jobs(db, analysis_id)[0]
    assert (job.status, job.last_error) == ("failed", "abandoned")
    assert get_report(client_a, analysis_id).json()["status"] == "ai_unavailable"
    assert request(client_a, analysis_id).json()["status"] == "pending"  # manual retry resets the budget
    run_reports()
    assert get_report(client_a, analysis_id).json()["status"] == "ready"


def test_expired_lease_is_reclaimed_and_finished_after_a_restart(client_a, db, counting, database_url):
    analysis_id = done_analysis(client_a)
    request(client_a, analysis_id)
    assert claim_report(db, 120) is not None  # the process holding it dies
    db.execute(update(Report).values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    dbmod.configure(database_url)  # restart
    assert process_report_once(dbmod.session_factory(), FAST)
    assert get_report(client_a, analysis_id).json()["status"] == "ready"


# --- deletion, access, isolation ------------------------------------------------------------------------------------

def test_deleting_the_analysis_while_a_job_runs_discards_the_result(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    request(client_a, analysis_id)
    job, token = claim_report(db, 120)
    inputs = week_inputs(db, db.get(Analysis, analysis_id), job.week_start)
    assert client_a.delete(f"/api/v1/analyses/{analysis_id}").status_code == 204
    from app.ai.runtime import Outcome
    from app.ai.schemas import WeeklyInsights

    assert not publish_report(db, job.id, token, inputs, Outcome(WeeklyInsights(), None, 1))
    assert db.scalar(select(func.count()).select_from(Report)) == 0
    assert run_reports() == 0


def test_deleted_while_queued_leaves_nothing_to_run(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    request(client_a, analysis_id)
    client_a.delete(f"/api/v1/analyses/{analysis_id}")
    assert run_reports() == 0 and counting.calls == 0


def test_revoked_session_cannot_read_or_request(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    db.execute(update(WorkspaceSession).values(revoked_at=datetime.now(UTC)))
    db.commit()
    assert get_report(client_a, analysis_id).status_code == 401
    assert request(client_a, analysis_id).status_code == 401
    assert jobs(db, analysis_id) == []


@postgres
def test_concurrent_identical_requests_make_one_job_and_one_generation(client_a, db, counting):
    analysis_id = done_analysis(client_a)
    barrier = threading.Barrier(6)

    def ask() -> int:
        barrier.wait(10)
        return request(client_a, analysis_id).status_code

    with ThreadPoolExecutor(6) as pool:
        assert set(pool.map(lambda _: ask(), range(6))) == {202}
    assert len(jobs(db, analysis_id)) == 1

    def work() -> None:
        while process_report_once(dbmod.session_factory(), FAST):
            pass

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda _: work(), range(3)))
    expected_chunks = -(-len(week_inputs(db, db.get(Analysis, analysis_id),
                                         datetime.fromisoformat(WEEK).date()).items) // 80)
    assert counting.calls == expected_chunks  # one generation, not one per request or per worker
    assert get_report(client_a, analysis_id).json()["status"] == "ready"


@postgres
def test_concurrent_requests_in_two_workspaces_stay_separate(client_a, client_b, db, counting):
    a, b = done_analysis(client_a), done_analysis(client_b)
    barrier = threading.Barrier(2)

    def ask(client, analysis_id) -> int:
        barrier.wait(10)
        return request(client, analysis_id).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda args: ask(*args), [(client_a, a), (client_b, b)]))
    assert codes == [202, 202]
    run_reports()
    assert get_report(client_a, a).json()["status"] == get_report(client_b, b).json()["status"] == "ready"
    assert get_report(client_b, a).status_code == 404 and request(client_b, a).status_code == 404
    for analysis_id in (a, b):
        rows = jobs(db, analysis_id)
        assert len(rows) == 1 and rows[0].workspace_id == db.get(Analysis, analysis_id).workspace_id
