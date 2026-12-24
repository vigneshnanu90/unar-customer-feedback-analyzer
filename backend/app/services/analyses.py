"""A2 analysis jobs: creation with idempotency, status reconciliation, retry of failed rows, purge."""

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.classify import classify_prompt, prompt_inputs
from app.ai.providers import LiveAIDisabled, Provider, fixture_provider, get_provider, worst_case_cost_usd
from app.ai.schemas import ReviewAnalysis, ReviewInput
from app.auth import Principal
from app.config import get_settings
from app.errors import ApiError, not_found
from app.models import Analysis, ReviewResult, Upload, UploadRow
from app.schemas import AnalysisOut, AnalysisStatusOut
from app.services.retention import purge_analysis

ACTIVE = ("queued", "running")


def provider_for_new_job(is_demo: bool) -> Provider:
    """Demo datasets always use the labelled fixture provider; uploads use the configured provider."""
    if is_demo:
        return fixture_provider()
    try:
        return get_provider()
    except LiveAIDisabled as exc:
        raise ApiError(503, "live_ai_disabled", "Live AI analysis is disabled until the owner approves it.",
                       [{"row": None, "field": None, "code": "live_ai_disabled", "message": str(exc)}]) from exc


def check_run_cost(texts: list[tuple[str, int, str]]) -> None:
    """Refuse a live run before any request when every review, with all its allowed attempts, could cost more than
    UNAR_AI_MAX_RUN_COST_USD. `texts` are (platform, rating, review text)."""
    settings = get_settings()
    attempts = settings.ai_max_retries + 1
    worst = attempts * sum(
        worst_case_cost_usd(classify_prompt.invoke(prompt_inputs(ReviewInput(
            review_id="x", platform=p, rating=r, review_text=t))).to_string(), ReviewAnalysis, settings)
        for p, r, t in texts)
    if worst > settings.ai_max_run_cost_usd:
        raise ApiError(422, "cost_ceiling",
                       f"This live analysis could cost up to ${worst:.2f}, above the run ceiling "
                       f"UNAR_AI_MAX_RUN_COST_USD (${settings.ai_max_run_cost_usd:.2f}). Nothing was sent.")


def get_analysis(db: Session, principal: Principal, analysis_id: str) -> Analysis:
    analysis = db.scalar(
        select(Analysis).where(Analysis.id == analysis_id, Analysis.workspace_id == principal.workspace_id)
    )
    if analysis is None:
        raise not_found("Analysis")
    return analysis


def state_counts(db: Session, analysis: Analysis) -> dict[str, int]:
    rows = db.execute(
        select(ReviewResult.state, func.count())
        .where(ReviewResult.analysis_id == analysis.id, ReviewResult.workspace_id == analysis.workspace_id)
        .group_by(ReviewResult.state)
    ).all()
    counts = {"pending": 0, "processing": 0, "done": 0, "failed": 0}
    counts.update({state: int(n) for state, n in rows})
    return counts


def analysis_out(db: Session, analysis: Analysis) -> AnalysisOut:
    c = state_counts(db, analysis)
    filename = db.scalar(select(Upload.filename).where(Upload.id == analysis.upload_id)) or ""
    return AnalysisOut(
        id=analysis.id, upload_id=analysis.upload_id, filename=filename, status=analysis.status,  # type: ignore[arg-type]
        mode=analysis.mode, provider=analysis.provider, is_demo=analysis.is_demo,  # type: ignore[arg-type]
        total=analysis.total, done=c["done"], failed=c["failed"], pending=c["pending"] + c["processing"],
        created_at=analysis.created_at, started_at=analysis.started_at, finished_at=analysis.finished_at,
    )


def status_out(db: Session, analysis: Analysis) -> AnalysisStatusOut:
    c = state_counts(db, analysis)
    total = analysis.total
    return AnalysisStatusOut(
        id=analysis.id, status=analysis.status, total=total,  # type: ignore[arg-type]
        done=c["done"], failed=c["failed"], pending=c["pending"], processing=c["processing"],
        progress=round((c["done"] + c["failed"]) / total, 4) if total else 0.0,
        reconciled=sum(c.values()) == total,
    )


def create_analysis(
    db: Session, principal: Principal, upload_id: str, idempotency_key: str | None
) -> tuple[Analysis, bool]:
    """Return (analysis, created). Replays by key or by upload return the existing job."""
    if idempotency_key is not None and not (0 < len(idempotency_key) <= 100):
        raise ApiError(422, "validation_error", "Idempotency-Key must be 1–100 characters.")
    if idempotency_key:
        existing = db.scalar(select(Analysis).where(
            Analysis.workspace_id == principal.workspace_id, Analysis.idempotency_key == idempotency_key))
        if existing is not None:
            if existing.upload_id != upload_id:
                raise ApiError(409, "conflict", "This Idempotency-Key was already used for a different upload.")
            return existing, False

    upload = db.scalar(select(Upload).where(Upload.id == upload_id, Upload.workspace_id == principal.workspace_id))
    if upload is None:
        raise not_found("Upload")
    existing = db.scalar(select(Analysis).where(
        Analysis.upload_id == upload.id, Analysis.workspace_id == principal.workspace_id))
    if existing is not None:
        return existing, False
    if upload.status != "validated" or upload.valid_rows == 0:
        raise ApiError(422, "empty_upload", "This upload has no valid rows, so there is nothing to analyse.")

    provider = provider_for_new_job(upload.is_demo)
    rows = db.scalars(select(UploadRow).where(
        UploadRow.upload_id == upload.id, UploadRow.workspace_id == principal.workspace_id
    ).order_by(UploadRow.row_number)).all()
    if provider.mode == "live":
        check_run_cost([(r.platform, r.rating, r.review_text) for r in rows])
    analysis = Analysis(
        workspace_id=principal.workspace_id, upload_id=upload.id, idempotency_key=idempotency_key,
        status="queued", mode=provider.mode, provider=provider.name, is_demo=upload.is_demo, total=len(rows),
    )
    db.add(analysis)
    try:
        db.flush()
        db.add_all(
            ReviewResult(
                analysis_id=analysis.id, workspace_id=principal.workspace_id, row_number=r.row_number,
                review_id=r.review_id, review_date=r.review_date, platform=r.platform, rating=r.rating,
                review_text=r.review_text, state="pending", attempts=0, resolution="open",
            )
            for r in rows
        )
        db.commit()
    except IntegrityError:
        # A concurrent duplicate submission won the race: return its job.
        db.rollback()
        winner = db.scalar(select(Analysis).where(
            Analysis.upload_id == upload.id, Analysis.workspace_id == principal.workspace_id))
        if winner is None:
            raise
        return winner, False
    return analysis, True


def retry_failed(db: Session, principal: Principal, analysis_id: str) -> Analysis:
    analysis = get_analysis(db, principal, analysis_id)  # permission re-checked on every retry
    # Lock the job row (PostgreSQL) so a concurrent retry or a worker finalizing the job cannot interleave with this.
    db.refresh(analysis, with_for_update=True)
    if analysis.status in ACTIVE:
        raise ApiError(409, "conflict", "The analysis is still running.")
    if analysis.mode == "live":
        failed = db.execute(select(ReviewResult.platform, ReviewResult.rating, ReviewResult.review_text).where(
            ReviewResult.analysis_id == analysis.id, ReviewResult.workspace_id == principal.workspace_id,
            ReviewResult.state == "failed")).all()
        try:
            check_run_cost([(p, r, t) for p, r, t in failed])
        except ApiError:
            db.rollback()
            raise
    reset = db.execute(
        update(ReviewResult)
        .where(ReviewResult.analysis_id == analysis.id, ReviewResult.workspace_id == principal.workspace_id,
               ReviewResult.state == "failed")
        .values(state="pending", last_error=None, lease_expires_at=None, claim_token=None, attempts=0)
    ).rowcount  # type: ignore[attr-defined]  # DML executes return CursorResult
    if not reset:
        db.rollback()
        raise ApiError(409, "conflict", "There are no failed rows to retry.")
    analysis.status = "queued"
    analysis.finished_at = None
    db.commit()
    return analysis


def delete_analysis(db: Session, principal: Principal, analysis_id: str) -> None:
    analysis = get_analysis(db, principal, analysis_id)
    analysis.status = "cancelled"  # in-flight worker writes are scoped to existing rows and become no-ops
    db.flush()
    purge_analysis(db, principal.workspace_id, analysis.id)
    db.commit()


def list_analyses(db: Session, principal: Principal, page: int, page_size: int) -> tuple[list[Analysis], int]:
    base = select(Analysis).where(Analysis.workspace_id == principal.workspace_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = db.scalars(
        base.order_by(Analysis.created_at.desc(), Analysis.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), int(total)
