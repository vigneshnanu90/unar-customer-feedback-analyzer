"""Worker ownership: fencing tokens, lease renewal, reclaim, late writes, deletion, retries and finalization.

Deterministic: time is a fake clock passed to the claim/renew functions, and slow models block on threading.Event
gates instead of sleeping. Tests that need real concurrent transactions (row locks, SKIP LOCKED) are marked
`postgres` and run when UNAR_TEST_DATABASE_URL points at PostgreSQL (as in CI).
"""

import threading
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from langchain_core.runnables import RunnableLambda
from sqlalchemy import func, select

from app import db as dbmod
from app.ai.fixture import _fixture_classify, fixture_insights_model
from app.ai.providers import Provider, fixture_provider
from app.ai.runtime import Outcome
from app.ai.schemas import ReviewAnalysis
from app.auth import Principal
from app.errors import ApiError
from app.models import Analysis, ReviewResult, WorkspaceSession
from app.services.analyses import create_analysis, delete_analysis, retry_failed, state_counts
from app.services.processing import (
    LeaseKeeper,
    claim_rows,
    finalize,
    persist_outcome,
    process_once,
    release_rows,
    renew_leases,
)
from tests.helpers import FAST, failing_provider, new_analysis, run_all, upload

postgres = pytest.mark.skipif(
    not __import__("os").environ.get("UNAR_TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="needs real concurrent transactions: set UNAR_TEST_DATABASE_URL to an isolated PostgreSQL database",
)


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def analysis_value(summary: str) -> Outcome[ReviewAnalysis]:
    return Outcome(ReviewAnalysis(sentiment="negative", category="delivery", urgency="medium", language="English",
                                  summary=summary, suggested_reply="We are sorry. Please share your order details."),
                   None, 1)


def gated_provider(gate: threading.Event, started: threading.Event | None = None, calls: Counter | None = None):
    """Fixture answers, but every model call waits for `gate` (a slow provider without wall-clock sleeps)."""

    def model(prompt):
        if calls is not None:
            calls[prompt.to_string()] += 1
        if started is not None:
            started.set()
        assert gate.wait(30), "test gate never opened"
        return _fixture_classify(prompt)

    return Provider("fixture", "demo", RunnableLambda(model), fixture_insights_model())


def counting_provider(calls: Counter) -> Provider:
    def model(prompt):
        calls[prompt.to_string()] += 1
        return _fixture_classify(prompt)

    return Provider("fixture", "demo", RunnableLambda(model), fixture_insights_model())


def fresh(db, analysis_id: str) -> Analysis:
    db.expire_all()
    found = db.get(Analysis, analysis_id)
    assert found is not None
    return found


def principal_for(db, analysis_id: str) -> Principal:
    analysis = fresh(db, analysis_id)
    session = db.scalar(select(WorkspaceSession).where(WorkspaceSession.workspace_id == analysis.workspace_id))
    return Principal(workspace_id=analysis.workspace_id, session_id=session.id)


# --- ownership and fencing ------------------------------------------------------------------------------------------

def test_each_claim_gets_its_own_token_and_disjoint_rows(client_a, db):
    analysis = fresh(db, new_analysis(client_a))
    first = claim_rows(db, analysis, limit=8, lease_seconds=120)
    second = claim_rows(db, analysis, limit=8, lease_seconds=120)
    assert len(first) == len(second) == 8
    assert {r.id for r in first}.isdisjoint({r.id for r in second})
    assert len({r.claim_token for r in first}) == 1 and len({r.claim_token for r in second}) == 1
    assert first[0].claim_token != second[0].claim_token


def test_slow_model_beyond_original_lease_keeps_rows_when_renewed(client_a, db):
    clock = FakeClock()
    analysis = fresh(db, new_analysis(client_a))
    rows = claim_rows(db, analysis, limit=20, lease_seconds=120, clock=clock)
    token = rows[0].claim_token
    keeper = LeaseKeeper(dbmod.session_factory(), token, [r.id for r in rows], 120, clock=clock)
    for _ in range(4):  # 4 × 100 s = 400 s of model time, far beyond the original 120 s lease
        clock.advance(100)
        assert keeper.renew() == {r.id for r in rows}
        # A second worker checking at the same moment finds nothing to reclaim.
        assert claim_rows(db, fresh(db, analysis.id), limit=20, lease_seconds=120, clock=clock) == []
    assert all(persist_outcome(db, r, token, analysis_value("late but still owner"), clock=clock) for r in rows)
    assert state_counts(db, analysis)["done"] == 20


def test_without_renewal_rows_are_reclaimed_and_the_late_result_is_discarded(client_a, db):
    clock = FakeClock()
    analysis = fresh(db, new_analysis(client_a))
    old = claim_rows(db, analysis, limit=5, lease_seconds=120, clock=clock)
    old_token = old[0].claim_token
    clock.advance(121)  # worker A paused (GC, network partition...) past its lease
    new = claim_rows(db, fresh(db, analysis.id), limit=5, lease_seconds=120, clock=clock)
    assert {r.id for r in new} == {r.id for r in old}
    new_token = new[0].claim_token
    assert new_token != old_token
    # A's heartbeat learns it lost the rows; A's late results are fenced off whether B already wrote or not.
    assert renew_leases(db, old_token, [r.id for r in old], 120, clock=clock) == set()
    assert not persist_outcome(db, old[0], old_token, analysis_value("stale from A"), clock=clock)
    assert persist_outcome(db, new[0], new_token, analysis_value("fresh from B"), clock=clock)
    assert not persist_outcome(db, old[0], old_token, analysis_value("stale from A again"), clock=clock)
    db.expire_all()
    assert db.get(ReviewResult, old[0].id).summary == "fresh from B"


def test_renewal_failure_does_not_crash_and_writes_stay_fenced(client_a, db):
    clock = FakeClock()
    analysis = fresh(db, new_analysis(client_a))
    rows = claim_rows(db, analysis, limit=3, lease_seconds=120, clock=clock)
    token = rows[0].claim_token
    attempts = threading.Event()
    calls = {"n": 0}

    def broken_factory():
        calls["n"] += 1
        if calls["n"] >= 2:
            attempts.set()
        raise ConnectionError("database unreachable")

    keeper = LeaseKeeper(broken_factory, token, [r.id for r in rows], 120, interval=0.01, clock=clock)
    with keeper:
        assert attempts.wait(5), "heartbeat stopped after the first failure"
    assert keeper.owns(rows[0].id)  # unknown ownership is not treated as lost; the database write decides
    clock.advance(121)
    taken = claim_rows(db, fresh(db, analysis.id), limit=3, lease_seconds=120, clock=clock)
    assert len(taken) == 3
    assert not persist_outcome(db, rows[0], token, analysis_value("from the cut-off worker"), clock=clock)


def test_ownership_checks_workspace_and_token(client_a, client_b, db):
    analysis = fresh(db, new_analysis(client_a))
    row = claim_rows(db, analysis, limit=1, lease_seconds=120)[0]
    assert not persist_outcome(db, row, str(uuid.uuid4()), analysis_value("written with a wrong token"))
    other_workspace = fresh(db, new_analysis(client_b)).workspace_id
    impostor = ReviewResult(id=row.id, analysis_id=row.analysis_id, workspace_id=other_workspace)
    assert not persist_outcome(db, impostor, row.claim_token, analysis_value("wrong workspace"))
    assert persist_outcome(db, row, row.claim_token, analysis_value("result from the owner"))
    assert not persist_outcome(db, row, row.claim_token, analysis_value("a second, late write"))  # done rows are final


def test_completed_rows_are_never_reclaimed(client_a, db):
    analysis_id = new_analysis(client_a)
    calls: Counter = Counter()
    run_all(counting_provider(calls))
    assert sum(calls.values()) == 20
    analysis = fresh(db, analysis_id)
    assert claim_rows(db, analysis, limit=50, lease_seconds=0) == []
    run_all(counting_provider(calls))
    assert sum(calls.values()) == 20


# --- crash, shutdown and restart ------------------------------------------------------------------------------------

def test_terminated_worker_rows_are_recovered_after_restart(client_a, db, database_url):
    analysis_id = new_analysis(client_a)
    claimed = claim_rows(db, fresh(db, analysis_id), limit=20, lease_seconds=120)  # then the process dies
    assert len(claimed) == 20
    db.close()
    dbmod.configure(database_url)  # "restart": new engine and sessions
    session = dbmod.session_factory()()
    try:
        assert not process_once(dbmod.session_factory(), FAST, fixture_provider())  # lease still live: hands off
        from sqlalchemy import update

        session.execute(update(ReviewResult).where(ReviewResult.analysis_id == analysis_id)
                        .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        session.commit()
        run_all()
        counts = state_counts(session, fresh(session, analysis_id))
        assert (counts["done"], counts["processing"]) == (20, 0)
        assert fresh(session, analysis_id).status == "completed"
    finally:
        session.close()


def test_stop_signal_saves_in_flight_reviews_and_releases_the_rest(client_a, db):
    analysis_id = new_analysis(client_a)
    stop, gate, started = threading.Event(), threading.Event(), threading.Event()
    settings = FAST.model_copy(update={"ai_max_concurrency": 1, "ai_timeout_seconds": 30})
    worker = threading.Thread(target=process_once,
                              args=(dbmod.session_factory(), settings, gated_provider(gate, started), stop))
    worker.start()
    assert started.wait(10)  # first review is with the model
    stop.set()  # shutdown requested
    gate.set()
    worker.join(30)
    counts = state_counts(db, fresh(db, analysis_id))
    assert counts["done"] == 1  # the in-flight review was saved
    assert counts["processing"] == 0 and counts["pending"] == 19  # the rest handed back immediately, no lease wait
    assert db.scalar(select(func.count()).where(ReviewResult.claim_token.is_not(None))) == 0


def test_release_only_touches_rows_of_the_same_claim(client_a, db):
    analysis = fresh(db, new_analysis(client_a))
    mine = claim_rows(db, analysis, limit=2, lease_seconds=120)
    theirs = claim_rows(db, analysis, limit=2, lease_seconds=120)
    assert release_rows(db, mine[0].claim_token, [r.id for r in mine + theirs]) == 2
    assert state_counts(db, analysis)["processing"] == 2


# --- provider failures and retries ----------------------------------------------------------------------------------

def test_temporary_provider_failure_is_retried_within_the_attempt_budget(client_a, db):
    analysis_id = new_analysis(client_a)
    seen: Counter = Counter()

    class RateLimited(Exception):
        status_code = 429

    def model(prompt):
        key = prompt.to_string()
        seen[key] += 1
        if seen[key] == 1:
            raise RateLimited("429")
        return _fixture_classify(prompt)

    flaky = Provider("fixture", "demo", RunnableLambda(model), fixture_insights_model())
    run_all(flaky, FAST.model_copy(update={"ai_max_retries": 2}))
    rows = db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id)).all()
    # The first call for each distinct text fails once (the sample repeats a few texts, so later copies pass the
    # first time).
    assert all(r.state == "done" for r in rows)
    assert sum(r.attempts for r in rows) == len(rows) + len(seen)
    assert max(r.attempts for r in rows) == 2
    assert fresh(db, analysis_id).status == "completed"


def test_retry_exhaustion_and_mixed_results_finish_as_partial(client_a, db):
    analysis_id = new_analysis(client_a)
    texts = [r.review_text for r in db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id))]
    bad = {t[:25] for t in texts[:3]}
    run_all(failing_provider(lambda t: any(b in t for b in bad)), FAST.model_copy(update={"ai_max_retries": 2}))
    counts = state_counts(db, fresh(db, analysis_id))
    assert (counts["done"], counts["failed"], counts["pending"], counts["processing"]) == (17, 3, 0, 0)
    failed = db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id,
                                                   ReviewResult.state == "failed")).all()
    assert all(r.attempts == 3 and r.last_error == "rate_limited" and r.claim_token is None for r in failed)
    assert fresh(db, analysis_id).status == "partial"


def test_stale_finalizer_cannot_end_a_job_that_was_retried(client_a, db):
    analysis_id = new_analysis(client_a)
    texts = [r.review_text for r in db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id))]
    run_all(failing_provider(lambda t: texts[0][:25] in t))
    assert fresh(db, analysis_id).status == "partial"
    other = dbmod.session_factory()()
    try:
        stale = other.get(Analysis, analysis_id)  # a worker that loaded the job earlier
        retry_failed(db, principal_for(db, analysis_id), analysis_id)
        assert not finalize(other, stale)
    finally:
        other.close()
    assert fresh(db, analysis_id).status == "queued"
    assert state_counts(db, fresh(db, analysis_id))["pending"] == 1


def test_duplicate_retry_is_rejected(client_a, db):
    analysis_id = new_analysis(client_a)
    texts = [r.review_text for r in db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id))]
    run_all(failing_provider(lambda t: texts[0][:25] in t))
    principal = principal_for(db, analysis_id)
    retry_failed(db, principal, analysis_id)
    with pytest.raises(ApiError) as second:
        retry_failed(db, principal, analysis_id)
    assert second.value.status == 409


# --- deletion during processing -------------------------------------------------------------------------------------

def test_deleting_an_analysis_mid_batch_discards_late_results_and_does_not_revive_it(client_a, db):
    analysis_id = new_analysis(client_a)
    gate, started = threading.Event(), threading.Event()
    settings = FAST.model_copy(update={"ai_timeout_seconds": 30})
    worker = threading.Thread(target=process_once,
                              args=(dbmod.session_factory(), settings, gated_provider(gate, started)))
    worker.start()
    assert started.wait(10)
    assert client_a.delete(f"/api/v1/analyses/{analysis_id}").status_code == 204
    gate.set()
    worker.join(30)
    assert not worker.is_alive()
    db.expire_all()
    assert db.get(Analysis, analysis_id) is None
    assert db.scalar(select(func.count()).where(ReviewResult.analysis_id == analysis_id)) == 0
    assert client_a.get(f"/api/v1/analyses/{analysis_id}/status").status_code == 404


# --- real concurrency (PostgreSQL) ----------------------------------------------------------------------------------

@postgres
def test_two_workers_racing_for_the_same_rows_never_share_one(client_a, db):
    analysis_id = new_analysis(client_a)
    barrier = threading.Barrier(4)

    def claim() -> list[str]:
        with dbmod.session_factory()() as session:
            barrier.wait(10)
            return [r.id for r in claim_rows(session, session.get(Analysis, analysis_id), 10, 120)]

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: claim(), range(4)))
    flat = [row for claimed in results for row in claimed]
    assert len(flat) == len(set(flat)) == 20


@postgres
def test_concurrent_workers_process_500_reviews_exactly_once(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-500.csv")
    calls: Counter = Counter()
    lock = threading.Lock()

    def model(prompt):
        with lock:
            calls[prompt.to_string()] += 1
        return _fixture_classify(prompt)

    provider = Provider("fixture", "demo", RunnableLambda(model), fixture_insights_model())

    def work() -> None:
        while process_once(dbmod.session_factory(), FAST, provider):
            pass

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: work(), range(4)))
    rows = db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id)).all()
    assert len(rows) == 500 and all(r.state == "done" and r.attempts == 1 for r in rows)
    assert sum(calls.values()) == 500  # no review was sent to the model twice
    status = client_a.get(f"/api/v1/analyses/{analysis_id}/status").json()
    assert (status["status"], status["done"], status["failed"], status["reconciled"]) == ("completed", 500, 0, True)


@postgres
def test_concurrent_finalizers_agree_once(client_a, db):
    analysis_id = new_analysis(client_a)
    run_all()
    from sqlalchemy import update

    db.execute(update(Analysis).where(Analysis.id == analysis_id).values(status="running", finished_at=None))
    db.commit()
    barrier = threading.Barrier(4)

    def fin() -> bool:
        with dbmod.session_factory()() as session:
            analysis = session.get(Analysis, analysis_id)
            barrier.wait(10)
            return finalize(session, analysis)

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: fin(), range(4)))
    assert results.count(True) == 1
    assert fresh(db, analysis_id).status == "completed"


@postgres
def test_concurrent_duplicate_submissions_create_one_job(client_a, db):
    up = upload(client_a).json()
    principal = principal_for(db, new_analysis(client_a))  # same workspace as the upload
    barrier = threading.Barrier(4)

    def submit() -> str:
        with dbmod.session_factory()() as session:
            barrier.wait(10)
            analysis, _ = create_analysis(session, principal, up["id"], "same-key")
            return analysis.id

    with ThreadPoolExecutor(4) as pool:
        ids = set(pool.map(lambda _: submit(), range(4)))
    assert len(ids) == 1
    assert db.scalar(select(func.count()).where(Analysis.upload_id == up["id"])) == 1


@postgres
def test_concurrent_retries_reset_rows_once(client_a, db):
    analysis_id = new_analysis(client_a)
    texts = [r.review_text for r in db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id))]
    run_all(failing_provider(lambda t: texts[0][:25] in t))
    principal = principal_for(db, analysis_id)
    barrier = threading.Barrier(3)

    def retry() -> str:
        with dbmod.session_factory()() as session:
            barrier.wait(10)
            try:
                retry_failed(session, principal, analysis_id)
                return "ok"
            except ApiError as exc:
                return str(exc.status)

    with ThreadPoolExecutor(3) as pool:
        outcomes = sorted(pool.map(lambda _: retry(), range(3)))
    assert outcomes == ["409", "409", "ok"]
    run_all()
    assert fresh(db, analysis_id).status == "completed"


def test_delete_principal_helper_is_scoped(client_a, client_b, db):
    """delete_analysis re-checks the workspace: B cannot delete A's job even with its id."""
    analysis_id = new_analysis(client_a)
    b_principal = principal_for(db, new_analysis(client_b))
    with pytest.raises(ApiError) as denied:
        delete_analysis(db, b_principal, analysis_id)
    assert denied.value.status == 404
    db.rollback()
    assert fresh(db, analysis_id) is not None
