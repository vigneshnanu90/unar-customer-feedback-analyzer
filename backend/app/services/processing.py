"""Resumable worker logic with fenced ownership.

Every claim stamps the rows it takes with a fresh `claim_token` and a lease. A worker may only renew the lease of,
or write a result to, rows that still carry its token, so a worker whose rows were reclaimed after its lease
expired (paused, partitioned or simply slow) can no longer overwrite the newer owner's result. While a batch runs,
a heartbeat renews the leases; each review is saved as soon as it finishes.

What this guarantees, and what it does not
- At most one result is stored per review row, and it comes from the row's current owner.
- Completed rows are never claimed again; deleted analyses are never written to or revived.
- Model calls are *at least once*, not exactly once: if a worker dies after the provider answered but before the
  result was saved, the next owner calls the model again. Providers bill each call; no provider idempotency key
  is used, so the duplicate cost is bounded by one extra call per review per crash.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, exists, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.ai.aspects import ASPECT_VERSION
from app.ai.classify import classify_stream
from app.ai.providers import LiveAIDisabled, Provider, fixture_provider, get_provider
from app.ai.runtime import Outcome
from app.ai.schemas import ReviewAnalysis, ReviewInput
from app.config import Settings, get_settings
from app.models import Analysis, ReviewAspect, ReviewResult, utcnow

log = logging.getLogger("unar.worker")

ACTIVE = ("queued", "running")
Clock = Callable[[], datetime]


def provider_for(analysis: Analysis) -> Provider | None:
    if analysis.provider == "fixture":
        return fixture_provider()
    try:
        provider = get_provider()
    except LiveAIDisabled:
        return None
    return provider if provider.name == analysis.provider else None


def provider_for_modes(modes: list[str]) -> Provider | None:
    """Provider for wording that spans many reviews (comparison, Ask Unar): the fixture when the data is demo
    data, else the configured live provider if every owner approval is in place, else None (AI unavailable)."""
    if not modes or set(modes) == {"demo"}:
        return fixture_provider()
    try:
        provider = get_provider()
    except LiveAIDisabled:
        return None
    return provider if provider.mode == "live" else None


def _claimable(analysis: Analysis, now: datetime):
    return and_(
        ReviewResult.analysis_id == analysis.id,
        ReviewResult.workspace_id == analysis.workspace_id,
        or_(ReviewResult.state == "pending",
            and_(ReviewResult.state == "processing", ReviewResult.lease_expires_at < now)),
    )


def _analysis_active(analysis_id: str, workspace_id: str):
    return exists().where(Analysis.id == analysis_id, Analysis.workspace_id == workspace_id,
                          Analysis.status.in_(ACTIVE))


def claim_rows(db: Session, analysis: Analysis, limit: int, lease_seconds: int, *, token: str | None = None,
               clock: Clock = utcnow) -> list[ReviewResult]:
    """Claim up to `limit` rows: pending, or processing with an expired lease (crash recovery).

    All rows claimed together share one new token; a later reclaim of any of them replaces it.
    """
    now = clock()
    token = token or str(uuid.uuid4())
    query = select(ReviewResult.id).where(_claimable(analysis, now)).order_by(ReviewResult.row_number).limit(limit)
    if db.get_bind().dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    candidates = db.scalars(query).all()
    claimed: list[str] = []
    lease = now + timedelta(seconds=lease_seconds)
    for row_id in candidates:
        # Conditional claim: only succeeds if nobody else claimed the row in between.
        result = db.execute(
            update(ReviewResult).where(ReviewResult.id == row_id, _claimable(analysis, now))
            .values(state="processing", lease_expires_at=lease, claim_token=token)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:  # type: ignore[attr-defined]  # DML executes return CursorResult
            claimed.append(row_id)
    db.commit()
    if not claimed:
        return []
    return list(db.scalars(select(ReviewResult).where(ReviewResult.id.in_(claimed)).order_by(ReviewResult.row_number)
                           .execution_options(populate_existing=True)))


def renew_leases(db: Session, token: str, row_ids: list[str], lease_seconds: int, *, clock: Clock = utcnow) -> set[str]:
    """Extend the lease of rows this claim still owns. Returns the ids still owned (others were lost)."""
    if not row_ids:
        return set()
    now = clock()
    owned = set(db.scalars(
        select(ReviewResult.id).where(ReviewResult.id.in_(row_ids), ReviewResult.claim_token == token,
                                      ReviewResult.state == "processing")
    ))
    if owned:
        db.execute(
            update(ReviewResult)
            .where(ReviewResult.id.in_(owned), ReviewResult.claim_token == token, ReviewResult.state == "processing")
            .values(lease_expires_at=now + timedelta(seconds=lease_seconds))
            .execution_options(synchronize_session=False)
        )
    db.commit()
    return owned


def persist_outcome(db: Session, row: ReviewResult, token: str, outcome: Outcome[ReviewAnalysis], *,
                    clock: Clock = utcnow) -> bool:
    """Store one result if, and only if, this claim still owns the row and its analysis is still active.

    One conditional UPDATE does the ownership, workspace and liveness checks together, so a deletion, retry or
    reclaim that commits first always wins. Returns False when the write was fenced off.
    """
    values: dict = {"attempts": ReviewResult.attempts + outcome.attempts, "lease_expires_at": None,
                    "claim_token": None, "processed_at": clock()}
    aspects = []
    if outcome.ok and outcome.value is not None:
        aspects = outcome.value.aspects
        values.update(state="done", last_error=None, aspect_version=ASPECT_VERSION,
                      **outcome.value.model_dump(exclude={"aspects"}))
    else:
        values.update(state="failed", last_error=outcome.error)
    result = db.execute(
        update(ReviewResult)
        .where(ReviewResult.id == row.id, ReviewResult.workspace_id == row.workspace_id,
               ReviewResult.claim_token == token, ReviewResult.state == "processing",
               _analysis_active(row.analysis_id, row.workspace_id))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    won = result.rowcount == 1  # type: ignore[attr-defined]
    if won and outcome.ok:
        # Same transaction as the fenced UPDATE: the aspects exist exactly when the result does.
        db.execute(delete(ReviewAspect).where(ReviewAspect.review_result_id == row.id))
        db.add_all([ReviewAspect(workspace_id=row.workspace_id, analysis_id=row.analysis_id, review_result_id=row.id,
                                 category=a.category, sentiment=a.sentiment, evidence=a.evidence) for a in aspects])
    db.commit()
    return won


def release_rows(db: Session, token: str, row_ids: list[str]) -> int:
    """Hand unstarted rows back (pending, no lease) so another worker can take them without waiting."""
    if not row_ids:
        return 0
    result = db.execute(
        update(ReviewResult)
        .where(ReviewResult.id.in_(row_ids), ReviewResult.claim_token == token, ReviewResult.state == "processing")
        .values(state="pending", lease_expires_at=None, claim_token=None)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]


def finalize(db: Session, analysis: Analysis) -> bool:
    """Set the terminal status when no row is pending or processing. Returns True if it changed.

    The analysis row is locked first (PostgreSQL), so a concurrent retry or second finalizer cannot interleave:
    the status is decided from the counts seen while holding the lock.
    """
    from app.services.analyses import state_counts

    locked = db.scalars(
        select(Analysis).where(Analysis.id == analysis.id, Analysis.status.in_(ACTIVE))
        .with_for_update().execution_options(populate_existing=True)
    ).first()
    if locked is None:  # deleted, cancelled or already finished by someone else
        db.rollback()
        return False
    counts = state_counts(db, locked)
    if counts["pending"] or counts["processing"]:
        db.rollback()
        return False
    if counts["failed"] == 0:
        locked.status = "completed"
    elif counts["done"] > 0:
        locked.status = "partial"
    else:
        locked.status = "failed"
    locked.finished_at = utcnow()
    db.commit()
    return True


class LeaseKeeper:
    """Heartbeat for one claim: renews its leases every `interval` seconds until stopped.

    `renew()` can also be called directly (tests drive it with a fake clock). If renewal fails because the database
    is unreachable, the worker keeps going: its writes are still fenced by the token, so the worst case is that
    another worker reclaims the rows after the lease expires and this worker's late results are discarded.
    """

    def __init__(self, factory: sessionmaker[Session], token: str, row_ids: list[str], lease_seconds: int, *,
                 interval: float | None = None, clock: Clock = utcnow) -> None:
        self.factory, self.token, self.lease_seconds, self.clock = factory, token, lease_seconds, clock
        self.interval = interval if interval is not None else max(1.0, lease_seconds / 3)
        self._lock = threading.Lock()
        self._pending = set(row_ids)  # claimed and not yet saved
        self._owned = set(row_ids)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def owns(self, row_id: str) -> bool:
        with self._lock:
            return row_id in self._owned

    def done(self, row_id: str) -> None:
        with self._lock:
            self._pending.discard(row_id)

    def renew(self) -> set[str]:
        with self._lock:
            ids = sorted(self._pending)
        with self.factory() as db:
            owned = renew_leases(db, self.token, ids, self.lease_seconds, clock=self.clock)
        lost = set(ids) - owned
        with self._lock:
            self._owned -= lost
        if lost:
            log.warning("lost ownership of %d row(s) to another worker; their results will be discarded", len(lost))
        return owned

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.renew()
            except Exception:  # keep heartbeating; see class docstring
                log.exception("lease renewal failed; will retry")

    def __enter__(self) -> "LeaseKeeper":
        self._thread = threading.Thread(target=self._run, daemon=True, name="unar-lease-keeper")
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)


def process_once(factory: sessionmaker[Session], settings: Settings | None = None,
                 provider: Provider | None = None, stop: threading.Event | None = None) -> bool:
    """Claim and process one batch from the oldest active analysis that has claimable rows.

    Returns True if rows were processed or a job was finalized; False when there is nothing to do now
    (including jobs whose rows are leased by another worker that may still be alive).
    When `stop` is set, reviews not yet sent to the model are released for another worker.
    """
    settings = settings or get_settings()
    rows: list[ReviewResult] = []
    token = str(uuid.uuid4())
    with factory() as db:
        active = db.scalars(select(Analysis).where(Analysis.status.in_(ACTIVE)).order_by(Analysis.created_at)).all()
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
            rows = claim_rows(db, analysis, settings.ai_batch_size, settings.lease_seconds, token=token)
            if rows:
                chosen, provider = analysis, job_provider
                break
            if finalize(db, analysis):
                return True
        if chosen is None or provider is None:
            return False
        analysis_id = chosen.id
        db.expunge_all()  # rows are read after this session closes
    inputs = [ReviewInput(review_id=r.review_id, platform=r.platform, rating=r.rating, review_text=r.review_text)
              for r in rows]

    keeper = LeaseKeeper(factory, token, [r.id for r in rows], settings.lease_seconds)
    skipped: list[str] = []

    def should_start(index: int) -> bool:
        return not (stop is not None and stop.is_set()) and keeper.owns(rows[index].id)

    with keeper, factory() as db:
        for index, outcome in classify_stream(inputs, provider, settings, should_start):
            row = rows[index]
            keeper.done(row.id)
            if outcome is None:
                skipped.append(row.id)
                continue
            if not outcome.ok:
                # The evidence for a failed review: which row, why, how many attempts and how long it took.
                log.warning("review row %s failed: %s after %d attempt(s) in %.1fs", row.id, outcome.error,
                            outcome.attempts, outcome.elapsed_seconds)
            if not persist_outcome(db, row, token, outcome):
                log.info("result for row %s discarded: ownership lost, or analysis deleted or finished", row.id)
        released = release_rows(db, token, skipped)
        if released:
            log.info("released %d unstarted row(s) for another worker", released)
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
