"""A1 upload service: validate, store valid rows, explain exclusions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal
from app.config import get_settings
from app.errors import ApiError, not_found
from app.models import Analysis, Upload, UploadRow
from app.schemas import UploadOut
from app.services.csv_validation import CsvFileError, validate_csv

PREVIEW_ROWS = 20


def create_upload(db: Session, principal: Principal, filename: str, raw: bytes, is_demo: bool = False) -> Upload:
    settings = get_settings()
    if len(raw) > settings.max_upload_bytes:
        raise ApiError(413, "payload_too_large", f"The file is larger than {settings.max_upload_bytes // 1024} KB.")
    try:
        result = validate_csv(raw, settings.max_upload_rows)
    except CsvFileError as exc:
        raise ApiError(422, "invalid_csv", str(exc), exc.details) from exc

    upload = Upload(
        workspace_id=principal.workspace_id,
        filename=(filename or "upload.csv")[:255],
        status="validated" if result.valid else "rejected",
        total_rows=result.total_rows,
        valid_rows=len(result.valid),
        excluded_rows=len(result.exclusions),
        exclusions=result.exclusions,
        extra_columns=result.extra_columns,
        is_demo=is_demo,
    )
    db.add(upload)
    db.flush()
    db.add_all(
        UploadRow(
            upload_id=upload.id, workspace_id=principal.workspace_id, row_number=r.row_number,
            review_id=r.review_id, review_date=r.review_date, platform=r.platform, rating=r.rating,
            review_text=r.review_text,
        )
        for r in result.valid
    )
    db.commit()
    return upload


def get_upload(db: Session, principal: Principal, upload_id: str) -> Upload:
    upload = db.scalar(select(Upload).where(Upload.id == upload_id, Upload.workspace_id == principal.workspace_id))
    if upload is None:
        raise not_found("Upload")
    return upload


def upload_out(db: Session, upload: Upload) -> UploadOut:
    preview_rows = db.scalars(
        select(UploadRow)
        .where(UploadRow.upload_id == upload.id, UploadRow.workspace_id == upload.workspace_id)
        .order_by(UploadRow.row_number)
        .limit(PREVIEW_ROWS)
    ).all()
    analysis_id = db.scalar(
        select(Analysis.id).where(Analysis.upload_id == upload.id, Analysis.workspace_id == upload.workspace_id)
    )
    return UploadOut.model_validate({
        "id": upload.id,
        "filename": upload.filename,
        "status": upload.status,
        "total_rows": upload.total_rows,
        "valid_rows": upload.valid_rows,
        "excluded_rows": upload.excluded_rows,
        "preview": [
            {"row": r.row_number, "review_id": r.review_id, "date": r.review_date, "platform": r.platform,
             "rating": r.rating, "review_text": r.review_text}
            for r in preview_rows
        ],
        "exclusions": upload.exclusions,
        "extra_columns": upload.extra_columns,
        "is_demo": upload.is_demo,
        "analysis_id": analysis_id,
        "created_at": upload.created_at,
    })
