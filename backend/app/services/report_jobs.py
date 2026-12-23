"""Background generation of weekly insights (chain 2), on the same worker as review analysis.

A job is the `reports` row for (analysis, week). The worker claims it with a fresh token and a lease, renews the
lease while the model works through the chunks, and publishes only if it still holds the token. Re-requesting
the job for changed data replaces the token, so an obsolete run cannot overwrite the newer one.

Failures are not retried automatically beyond run_bounded's per-chunk retries: the job is marked failed and the
user can retry it. A job whose worker keeps dying is reclaimed at most MAX_CLAIMS times, then marked failed.
"""

import logging
import threading
import uuid
from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.ai.insights import CHUNK_SIZE, generate_insights, render_items
from app.ai.prompts import insights_prompt
from app.ai.providers import worst_case_cost_usd
from app.ai.runtime import Outcome
from app.ai.schemas import WeeklyInsights
from app.config import Settings, get_settings
from app.models import Analysis, Report, utcnow
from app.services.processing import Clock, provider_for
from app.services.reports import PROMPT_VERSION, WeekInputs, week_inputs

log = logging.getLogger("unar.reports")

MAX_CLAIMS = 3


def _claimable(now):
    return or_(Report.status == "pending",
               and_(Report.status == "processing", Report.lease_expires_at < now))


def claim_report(db: Session, lease_seconds: int, *, clock: Clock = utcnow) -> tuple[Report, str] | None:
    """Claim the oldest queued (or abandoned) job. Returns (job, token) or None."""
    now = clock()
    query = select(Report.id).where(_claimable(now)).order_by(Report.requested_at, Report.id).limit(5)
    if db.get_bind().dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    for job_id in db.scalars(query).all():
        job = db.get(Report, job_id, populate_existing=True)
        if job is None:
            continue
        if job.attempts >= MAX_CLAIMS:  # a worker died on this job every time: stop, let the user retry
            db.execute(update(Report).where(Report.id == job_id, _claimable(now))
                       .values(status="failed", last_error="abandoned", claim_token=None, lease_expires_at=None,
                               finished_at=now)
                       .execution_options(synchronize_session=False))
            continue
        token = str(uuid.uuid4())
        result = db.execute(
            update(Report).where(Report.id == job_id, _claimable(now))
            .values(status="processing", claim_token=token, lease_expires_at=now + timedelta(seconds=lease_seconds),
                    attempts=Report.attempts + 1)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:  # type: ignore[attr-defined]
            db.commit()
            claimed = db.get(Report, job_id, populate_existing=True)
            assert claimed is not None
            return claimed, token
    db.commit()
    return None


def renew_report(db: Session, job_id: str, token: str, lease_seconds: int, *, clock: Clock = utcnow) -> bool:
    result = db.execute(
        update(Report).where(Report.id == job_id, Report.claim_token == token, Report.status == "processing")
        .values(lease_expires_at=clock() + timedelta(seconds=lease_seconds))
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1  # type: ignore[attr-defined]


def publish_report(db: Session, job_id: str, token: str, inputs: WeekInputs, outcome: Outcome[WeeklyInsights], *,
                   clock: Clock = utcnow) -> bool:
    """Store the job's result if this worker still owns it. Returns False when fenced off (re-queued or deleted)."""
    now = clock()
    if outcome.ok and outcome.value is not None:
        values = {"status": "ready", "last_error": None, "fingerprint": inputs.fingerprint,
                  "prompt_version": PROMPT_VERSION,
                  "payload": {"complaints": [t.model_dump() for t in outcome.value.complaints],
                              "praises": [t.model_dump() for t in outcome.value.praises],
                              "actions": [a.model_dump() for a in outcome.value.actions]}}
    else:
        values = {"status": "failed", "last_error": (outcome.error or "provider_error")[:32], "payload": None}
    result = db.execute(
        update(Report).where(Report.id == job_id, Report.claim_token == token, Report.status == "processing")
        .values(**values, claim_token=None, lease_expires_at=None, finished_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1  # type: ignore[attr-defined]


def report_cost_usd(inputs: WeekInputs, settings: Settings) -> float:
    """Worst-case price of the whole job: every chunk, each with all allowed attempts (cf. cost_guarded)."""
    attempts = settings.ai_max_retries + 1
    total = 0.0
    for start in range(0, len(inputs.items), CHUNK_SIZE):
        chunk = inputs.items[start:start + CHUNK_SIZE]
        prompt = insights_prompt.format(week_label=inputs.label, items=render_items(chunk))
        total += worst_case_cost_usd(prompt, WeeklyInsights, settings) * attempts
    return total


def _generate(inputs: WeekInputs, settings: Settings) -> Outcome[WeeklyInsights]:
    provider = provider_for(inputs.analysis)
    if provider is None:
        return Outcome(None, "provider_unavailable", 0)
    if provider.mode == "live":
        cost = report_cost_usd(inputs, settings)
        if cost > settings.ai_max_report_cost_usd:
            log.warning("insights job refused: worst case $%.4f exceeds UNAR_AI_MAX_REPORT_COST_USD $%.4f",
                        cost, settings.ai_max_report_cost_usd)
            return Outcome(None, "cost_ceiling", 0)
    return generate_insights(inputs.items, inputs.label, provider, settings)


def process_report_once(factory: sessionmaker[Session], settings: Settings | None = None) -> bool:
    """Run one queued insights job. Returns True if a job was claimed."""
    settings = settings or get_settings()
    with factory() as db:
        claimed = claim_report(db, settings.lease_seconds)
        if claimed is None:
            return False
        job, token = claimed
        job_id = job.id
        analysis = db.scalar(select(Analysis).where(Analysis.id == job.analysis_id,
                                                    Analysis.workspace_id == job.workspace_id))
        if analysis is None:  # deleted while queued; the row is cascaded away with it
            return True
        inputs = week_inputs(db, analysis, job.week_start)  # current data, not what it was when requested
        db.expunge_all()

    stop = threading.Event()

    def heartbeat() -> None:
        interval = max(1.0, settings.lease_seconds / 3)
        while not stop.wait(interval):
            try:
                with factory() as s:
                    if not renew_report(s, job_id, token, settings.lease_seconds):
                        return  # re-queued or deleted: our result will be discarded anyway
            except Exception:
                log.exception("report lease renewal failed; will retry")

    beat = threading.Thread(target=heartbeat, daemon=True, name="unar-report-lease")
    beat.start()
    try:
        outcome = _generate(inputs, settings) if inputs.items else Outcome(None, "insufficient_data", 0)
    finally:
        stop.set()
        beat.join(timeout=5)
    if not outcome.ok:
        # Error code only (never review text): makes provider/guardrail failures visible to operators.
        log.warning("weekly insights failed for analysis %s week %s: %s", inputs.analysis.id, inputs.week_start,
                    outcome.error)
    with factory() as db:
        if not publish_report(db, job_id, token, inputs, outcome):
            log.info("insights for analysis %s week %s discarded: job re-queued or deleted meanwhile",
                     inputs.analysis.id, inputs.week_start)
    return True


def drain_reports(factory: sessionmaker[Session], settings: Settings | None = None, max_jobs: int = 1000) -> int:
    n = 0
    while n < max_jobs and process_report_once(factory, settings):
        n += 1
    return n
