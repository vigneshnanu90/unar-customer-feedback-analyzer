"""Deletion and retention. Children are deleted explicitly (cascades are only a safety net)."""

from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Analysis,
    ReplyDraft,
    Report,
    ReviewAspect,
    ReviewResult,
    Upload,
    UploadRow,
    WorkspaceSession,
    utcnow,
)


def purge_upload(db: Session, workspace_id: str, upload_id: str) -> None:
    analysis_ids = db.scalars(
        select(Analysis.id).where(Analysis.workspace_id == workspace_id, Analysis.upload_id == upload_id)
    ).all()
    for analysis_id in analysis_ids:
        purge_analysis(db, workspace_id, analysis_id, include_upload=False)
    db.execute(delete(UploadRow).where(UploadRow.workspace_id == workspace_id, UploadRow.upload_id == upload_id))
    db.execute(delete(Upload).where(Upload.workspace_id == workspace_id, Upload.id == upload_id))


def purge_analysis(db: Session, workspace_id: str, analysis_id: str, include_upload: bool = True) -> None:
    """Remove an analysis, its results and reports, and (by default) its source upload."""
    upload_id = db.scalar(
        select(Analysis.upload_id).where(Analysis.workspace_id == workspace_id, Analysis.id == analysis_id)
    )
    db.execute(delete(Report).where(Report.workspace_id == workspace_id, Report.analysis_id == analysis_id))
    db.execute(delete(ReviewAspect).where(ReviewAspect.workspace_id == workspace_id,
                                          ReviewAspect.analysis_id == analysis_id))
    review_ids = select(ReviewResult.id).where(ReviewResult.workspace_id == workspace_id,
                                               ReviewResult.analysis_id == analysis_id)
    db.execute(delete(ReplyDraft).where(ReplyDraft.workspace_id == workspace_id,
                                        ReplyDraft.review_result_id.in_(review_ids)))
    db.execute(
        delete(ReviewResult).where(ReviewResult.workspace_id == workspace_id, ReviewResult.analysis_id == analysis_id)
    )
    db.execute(delete(Analysis).where(Analysis.workspace_id == workspace_id, Analysis.id == analysis_id))
    if include_upload and upload_id:
        db.execute(delete(UploadRow).where(UploadRow.workspace_id == workspace_id, UploadRow.upload_id == upload_id))
        db.execute(delete(Upload).where(Upload.workspace_id == workspace_id, Upload.id == upload_id))


def purge_expired(db: Session, retention_days: int, now: datetime | None = None) -> dict[str, int]:
    """Purge batches and derived data older than the retention window, and expired sessions."""
    now = now or utcnow()
    cutoff = now - timedelta(days=retention_days)
    old_uploads = db.execute(select(Upload.workspace_id, Upload.id).where(Upload.created_at < cutoff)).all()
    for workspace_id, upload_id in old_uploads:
        purge_upload(db, workspace_id, upload_id)
    expired = db.execute(
        delete(WorkspaceSession).where(WorkspaceSession.expires_at < now)
    ).rowcount  # type: ignore[attr-defined]  # DML executes return CursorResult
    db.commit()
    return {"uploads": len(old_uploads), "sessions": int(expired or 0)}
