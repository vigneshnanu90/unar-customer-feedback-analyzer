"""Resumable worker logic. Rows are claimed transactionally with a lease and checkpointed one by one."""

import logging
from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.ai.classify import classify_batch
from app.ai.providers import LiveAIDisabled, Provider, fixture_provider, get_provider
from app.ai.schemas import ReviewInput
from app.config import Settings, get_settings
from app.models import Analysis, ReviewResult, utcnow

log = logging.getLogger("unar.worker")


def provider_for(analysis: Analysis) -> Provider | None:
    if analysis.provider == "fixture":
        return fixture_provider()
    try:
        provider = get_provider()
    except LiveAIDisabled:
        return None
    return provider if provider.name == analysis.provider else None


def _claimable(analysis: Analysis, now):
    return and_(
        ReviewResult.analysis_id == analysis.id,
        ReviewResult.workspace_id == analysis.workspace_id,
        or_(ReviewResult.state == "pending",
            and_(ReviewResult.state == "processing", ReviewResult.lease_expires_at < now)),
    )


def claim_rows(db: Session, analysis: Analysis, limit: int, lease_seconds: int) -> list[ReviewResult]:
    """Claim up to `limit` rows: pending, or processing with an expired lease (crash recovery)."""
    now = utcnow()
    query = select(ReviewResult.id).where(_claimable(analysis, now)).order_by(ReviewResult.row_number).limit(limit)
    if db.get_bind().dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    candidates = db.scalars(query).all()
    claimed: list[str] = []
    lease = now + timedelta(seconds=lease_seconds)
    for row_id in candidates:
        # Optimistic claim: only succeeds if nobody else claimed the row in between.
        result = db.execute(
            update(ReviewResult).where(ReviewResult.id == row_id, _claimable(analysis, now))
            .values(state="processing", lease_expires_at=lease)
        )
        if result.rowcount == 1:  # type: ignore[attr-defined]  # DML executes return CursorResult
            claimed.append(row_id)
    db.commit()
    if not claimed:
        return []
    return list(db.scalars(select(ReviewResult).where(ReviewResult.id.in_(claimed)).order_by(ReviewResult.row_number)))


def finalize(db: Session, analysis: Analysis) -> bool:
    """Set the terminal status when no row is pending or processing. Returns True if it changed."""
    from app.services.analyses import state_counts

    counts = state_counts(db, analysis)
    if counts["pending"] or counts["processing"]:
        return False
    if counts["failed"] == 0:
        analysis.status = "completed"
    elif counts["done"] > 0:
        analysis.status = "partial"
    else:
        analysis.status = "failed"
    analysis.finished_at = utcnow()
    db.commit()
    return True


def process_once(factory: sessionmaker[Session], settings: Settings | None = None,
                 provider: Provider | None = None) -> bool:
    """Claim and process one batch from the oldest active analysis that has claimable rows.

    Returns True if rows were processed or a job was finalized; False when there is nothing to do now
    (including jobs whose rows are leased by another worker that may still be alive).
    """
    settings = settings or get_settings()
    rows: list[ReviewResult] = []
    with factory() as db:
        active = db.scalars(
            select(Analysis).where(Analysis.status.in_(("queued", "running"))).order_by(Analysis.created_at)
        ).all()
        chosen: Analysis | None = None
        for analysis in active:
            job_provider = provider or provider_for(analysis)
            if job_provider is None:
                log.warning("analysis %s waits: provider %s unavailable", analysis.id, analysis.provider)
                continue
            if analysis.status == "queued":
                analysis.status = "running"
                analysis.started_at = analysis.started_at or utcnow()
                db.commit()
            rows = claim_rows(db, analysis, settings.ai_batch_size, settings.lease_seconds)
            if rows:
                chosen, provider = analysis, job_provider
                break
            if finalize(db, analysis):
                return True
        if chosen is None or provider is None:
            return False
        inputs = [ReviewInput(review_id=r.review_id, platform=r.platform, rating=r.rating,
                              review_text=r.review_text) for r in rows]
        analysis_id, workspace_id = chosen.id, chosen.workspace_id

    outcomes = classify_batch(inputs, provider, settings)

    with factory() as db:
        for row, outcome in zip(rows, outcomes, strict=True):
            # Re-check that the job still exists in its workspace before every write (deletion cancels).
            still_active = db.scalar(select(Analysis.id).where(
                Analysis.id == analysis_id, Analysis.workspace_id == workspace_id,
                Analysis.status.in_(("queued", "running"))))
            if still_active is None:
                db.rollback()
                return True
            values: dict = {"attempts": ReviewResult.attempts + outcome.attempts, "lease_expires_at": None,
                            "processed_at": utcnow()}
            if outcome.ok and outcome.value is not None:
                values.update(state="done", last_error=None, **outcome.value.model_dump())
            else:
                values.update(state="failed", last_error=outcome.error)
            db.execute(
                update(ReviewResult)
                .where(ReviewResult.id == row.id, ReviewResult.workspace_id == workspace_id,
                       ReviewResult.state == "processing")
                .values(**values)
            )
            db.commit()  # checkpoint each row independently
        current = db.get(Analysis, analysis_id)
        if current is not None:
            finalize(db, current)
    return True


def drain(factory: sessionmaker[Session], settings: Settings | None = None, provider: Provider | None = None,
          max_batches: int = 10_000) -> int:
    """Process until no active work remains (used by tests and the demo)."""
    n = 0
    while n < max_batches and process_once(factory, settings, provider):
        n += 1
    return n
