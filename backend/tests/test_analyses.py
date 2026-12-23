"""A2 analysis jobs: 202 + idempotency, progress, crash recovery, 429/timeout/malformed, retry, delete."""

from datetime import timedelta

from sqlalchemy import func, select, update

from app import db as dbmod
from app.models import Analysis, ReviewResult, utcnow
from app.services.processing import claim_rows
from tests.helpers import FAST, failing_provider, new_analysis, run_all, run_batch, start, upload


def status(client, analysis_id):
    return client.get(f"/api/v1/analyses/{analysis_id}/status").json()


def test_start_returns_202_and_replays_are_idempotent(client_a):
    up = upload(client_a).json()
    first = start(client_a, up["id"], key="key-1")
    assert first.status_code == 202
    body = first.json()
    assert body["status"] == "queued" and body["total"] == 20 and body["mode"] == "demo"
    assert start(client_a, up["id"], key="key-1").json()["id"] == body["id"]  # same key
    assert start(client_a, up["id"]).json()["id"] == body["id"]  # same upload, no key
    other = upload(client_a).json()
    conflict = start(client_a, other["id"], key="key-1")
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "conflict"
    assert client_a.get(f"/api/v1/uploads/{up['id']}").json()["analysis_id"] == body["id"]


def test_progress_is_reconciled_while_running_and_after_refresh(client_a):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    assert status(client_a, analysis_id)["status"] == "queued"
    assert run_batch()
    s = status(client_a, analysis_id)
    assert s["status"] == "running" and s["done"] == 20 and s["pending"] == 180 and s["reconciled"]
    assert status(client_a, analysis_id) == s  # a refresh reads the same persisted progress
    run_all()
    s = status(client_a, analysis_id)
    assert s["status"] == "completed" and s["done"] == 200 and s["progress"] == 1.0 and s["reconciled"]


def test_500_rows_complete_without_duplicate_results(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-500.csv")
    batches = run_all()
    assert batches >= 25
    s = status(client_a, analysis_id)
    assert (s["status"], s["done"], s["failed"]) == ("completed", 500, 0)
    distinct = db.scalar(select(func.count(func.distinct(ReviewResult.review_id)))
                         .where(ReviewResult.analysis_id == analysis_id))
    assert distinct == 500 == db.scalar(select(func.count()).where(ReviewResult.analysis_id == analysis_id))


def test_crash_mid_batch_resumes_unfinished_rows(client_a, db):
    analysis_id = new_analysis(client_a)
    analysis = db.get(Analysis, analysis_id)
    # Worker 1 claims 10 rows and "crashes" (never writes results).
    claimed = claim_rows(db, analysis, limit=10, lease_seconds=120)
    assert len(claimed) == 10
    # Worker 2 processes everything else but must not steal leased rows.
    run_all()
    s = status(client_a, analysis_id)
    assert (s["done"], s["processing"], s["status"]) == (10, 10, "running")
    # Lease expires → the leased rows are resumed exactly once.
    db.execute(update(ReviewResult).where(ReviewResult.analysis_id == analysis_id, ReviewResult.state == "processing")
               .values(lease_expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    run_all()
    s = status(client_a, analysis_id)
    assert (s["done"], s["processing"], s["status"]) == (20, 0, "completed")


def test_rate_limit_timeout_and_malformed_rows_become_needs_review_then_retry(client_a, db):
    analysis_id = new_analysis(client_a)
    rows = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"page_size": 100}).json()["items"]
    texts = [r["review_text"] for r in rows]
    bad_429, bad_malformed = texts[0][:30], texts[1][:30]
    flaky = failing_provider(lambda t: bad_429 in t, "RATE")
    run_all(flaky)
    s = status(client_a, analysis_id)
    expected_failed = sum(1 for t in texts if bad_429 in t)
    assert s["status"] == "partial" and s["failed"] == expected_failed and s["reconciled"]
    failed = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"status": "needs_review"}).json()
    assert all(r["last_error"] == "rate_limited" and r["attempts"] == 3 for r in failed["items"])

    done_before = {r.id: r.processed_at for r in db.scalars(select(ReviewResult).where(
        ReviewResult.analysis_id == analysis_id, ReviewResult.state == "done"))}
    res = client_a.post(f"/api/v1/analyses/{analysis_id}/retry")
    assert res.status_code == 202 and res.json()["status"] == "queued"
    run_all(failing_provider(lambda t: bad_malformed in t, "MALFORMED"))
    db.expire_all()
    # Previously successful rows were not reprocessed.
    for row_id, processed_at in done_before.items():
        assert db.get(ReviewResult, row_id).processed_at == processed_at
    s = status(client_a, analysis_id)
    assert s["status"] in ("completed", "partial")
    assert s["done"] + s["failed"] == 20


def test_timeout_marks_row_failed(client_a):
    analysis_id = new_analysis(client_a)
    first = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"page_size": 1}).json()["items"][0]
    needle = first["review_text"][:25]
    settings = FAST.model_copy(update={"ai_timeout_seconds": 0.2})
    run_all(failing_provider(lambda t: needle in t, "SLEEP"), settings)
    failed = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"status": "needs_review"}).json()
    assert failed["total"] >= 1 and failed["items"][0]["last_error"] == "timeout"


def test_retry_conflicts(client_a):
    analysis_id = new_analysis(client_a)
    res = client_a.post(f"/api/v1/analyses/{analysis_id}/retry")
    assert res.status_code == 409  # still queued
    run_all()
    res = client_a.post(f"/api/v1/analyses/{analysis_id}/retry")
    assert res.status_code == 409 and "no failed rows" in res.json()["error"]["message"]


def test_delete_cancels_pending_work_and_purges(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_batch()
    assert client_a.delete(f"/api/v1/analyses/{analysis_id}").status_code == 204
    assert client_a.get(f"/api/v1/analyses/{analysis_id}/status").status_code == 404
    assert client_a.get(f"/api/v1/analyses/{analysis_id}/export").status_code == 404
    assert run_batch() is False
    assert db.scalar(select(func.count()).where(ReviewResult.analysis_id == analysis_id)) == 0
    assert client_a.get("/api/v1/analyses").json()["total"] == 0


def test_delete_during_classification_discards_in_flight_results(client_a, db):
    analysis_id = new_analysis(client_a)

    def delete_mid_flight(text):
        if not getattr(delete_mid_flight, "done", False):
            delete_mid_flight.done = True
            client_a.delete(f"/api/v1/analyses/{analysis_id}")
        return False

    run_batch(failing_provider(delete_mid_flight))
    assert db.scalar(select(func.count()).where(ReviewResult.analysis_id == analysis_id)) == 0
    assert db.get(Analysis, analysis_id) is None


def test_demo_is_labelled_and_idempotent(client_a):
    first = client_a.post("/api/v1/demo", headers={"Idempotency-Key": "demo-1"})
    assert first.status_code == 202
    body = first.json()
    assert body["is_demo"] and body["mode"] == "demo" and body["provider"] == "fixture" and body["total"] == 200
    assert body["filename"].startswith("Demo")
    assert client_a.post("/api/v1/demo", headers={"Idempotency-Key": "demo-1"}).json()["id"] == body["id"]


def test_history_lists_newest_first_with_counts(client_a):
    a1 = new_analysis(client_a)
    a2 = new_analysis(client_a)
    run_all()
    page = client_a.get("/api/v1/analyses", params={"page_size": 1}).json()
    assert page["total"] == 2 and len(page["items"]) == 1 and page["items"][0]["id"] in (a1, a2)
    full = client_a.get("/api/v1/analyses").json()["items"]
    assert {i["id"] for i in full} == {a1, a2} and all(i["done"] == 20 for i in full)


def test_live_provider_disabled_returns_503(client_a, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_provider", "gemini")
    up = upload(client_a).json()
    res = start(client_a, up["id"])
    assert res.status_code == 503 and res.json()["error"]["code"] == "live_ai_disabled"
    # The demo dataset still works because demo mode always uses the labelled fixture provider.
    assert client_a.post("/api/v1/demo").status_code == 202


def test_session_factory_is_shared():
    assert dbmod.session_factory() is dbmod.session_factory()
