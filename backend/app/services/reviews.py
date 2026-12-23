"""A3 reviews: combined filters, triage (resolve / reopen), Excel-safe export."""

import csv
import io
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.auth import Principal
from app.errors import ApiError, not_found
from app.models import Analysis, ReviewResult, utcnow
from app.schemas import ReviewOut

EXPORT_COLUMNS = ["review_id", "date", "platform", "rating", "review_text", "sentiment", "category", "urgency",
                  "language", "summary", "suggested_reply", "status"]
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
STATUSES = {"open", "resolved", "needs_review", "pending"}


@dataclass
class ReviewFilters:
    q: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    platform: list[str] = field(default_factory=list)
    language: list[str] = field(default_factory=list)
    rating: list[int] = field(default_factory=list)
    category: list[str] = field(default_factory=list)
    urgency: list[str] = field(default_factory=list)
    sentiment: list[str] = field(default_factory=list)
    status: list[str] = field(default_factory=list)


def triage_status(row: ReviewResult) -> str:
    if row.state == "failed":
        return "needs_review"
    if row.state in ("pending", "processing"):
        return "pending"
    return row.resolution


def review_out(row: ReviewResult, mode: str) -> ReviewOut:
    return ReviewOut(
        id=row.id, analysis_id=row.analysis_id, review_id=row.review_id, row=row.row_number, date=row.review_date,
        platform=row.platform, rating=row.rating, review_text=row.review_text, state=row.state,  # type: ignore[arg-type]
        sentiment=row.sentiment, category=row.category, urgency=row.urgency, language=row.language,
        summary=row.summary, suggested_reply=row.suggested_reply, status=triage_status(row),  # type: ignore[arg-type]
        attempts=row.attempts, last_error=row.last_error, resolved_at=row.resolved_at, mode=mode,  # type: ignore[arg-type]
    )


def _status_clause(status: str):
    return {
        "open": and_(ReviewResult.state == "done", ReviewResult.resolution == "open"),
        "resolved": and_(ReviewResult.state == "done", ReviewResult.resolution == "resolved"),
        "needs_review": ReviewResult.state == "failed",
        "pending": ReviewResult.state.in_(("pending", "processing")),
    }[status]


def filtered_query(analysis: Analysis, f: ReviewFilters) -> Select:
    bad = [s for s in f.status if s not in STATUSES]
    if bad:
        raise ApiError(422, "validation_error", "Unknown status filter.",
                       [{"row": None, "field": "status", "code": "invalid", "message": ", ".join(bad)}])
    query = select(ReviewResult).where(
        ReviewResult.analysis_id == analysis.id, ReviewResult.workspace_id == analysis.workspace_id
    )
    if f.q and f.q.strip():
        needle = f"%{f.q.strip()[:200]}%"
        query = query.where(or_(ReviewResult.review_text.ilike(needle), ReviewResult.review_id.ilike(needle),
                                ReviewResult.summary.ilike(needle)))
    if f.date_from:
        query = query.where(ReviewResult.review_date >= f.date_from)
    if f.date_to:
        query = query.where(ReviewResult.review_date <= f.date_to)
    for column, values in ((ReviewResult.platform, f.platform), (ReviewResult.language, f.language),
                           (ReviewResult.rating, f.rating), (ReviewResult.category, f.category),
                           (ReviewResult.urgency, f.urgency), (ReviewResult.sentiment, f.sentiment)):
        if values:
            query = query.where(column.in_(values))
    if f.status:
        query = query.where(or_(*[_status_clause(s) for s in f.status]))
    return query


def list_reviews(db: Session, analysis: Analysis, f: ReviewFilters, page: int, page_size: int
                 ) -> tuple[list[ReviewResult], int]:
    query = filtered_query(analysis, f)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    urgency_rank = case((ReviewResult.urgency == "high", 0), (ReviewResult.urgency == "medium", 1),
                        (ReviewResult.urgency == "low", 2), else_=3)
    items = db.scalars(
        query.order_by(urgency_rank, ReviewResult.review_date.desc(), ReviewResult.review_id)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), int(total)


def get_review(db: Session, principal: Principal, review_pk: str) -> tuple[ReviewResult, Analysis]:
    row = db.scalar(select(ReviewResult).where(
        ReviewResult.id == review_pk, ReviewResult.workspace_id == principal.workspace_id))
    if row is None:
        raise not_found("Review")
    analysis = db.scalar(select(Analysis).where(
        Analysis.id == row.analysis_id, Analysis.workspace_id == principal.workspace_id))
    if analysis is None:
        raise not_found("Review")
    return row, analysis


def set_resolution(db: Session, principal: Principal, review_pk: str, status: str) -> tuple[ReviewResult, Analysis]:
    row, analysis = get_review(db, principal, review_pk)
    if row.state != "done":
        raise ApiError(409, "conflict", "Only analysed reviews can be resolved or reopened.")
    row.resolution = status  # urgency is deliberately untouched
    row.resolved_at = utcnow() if status == "resolved" else None
    db.commit()
    return row, analysis


def neutralize(value: object) -> str:
    """Excel-safe cell: prefix formula-looking values with an apostrophe."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text


def export_csv(db: Session, analysis: Analysis) -> bytes:
    rows = db.scalars(select(ReviewResult).where(
        ReviewResult.analysis_id == analysis.id, ReviewResult.workspace_id == analysis.workspace_id
    ).order_by(ReviewResult.row_number)).all()
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(EXPORT_COLUMNS)
    for r in rows:
        writer.writerow([neutralize(v) for v in (
            r.review_id, r.review_date.isoformat(), r.platform, r.rating, r.review_text, r.sentiment, r.category,
            r.urgency, r.language, r.summary, r.suggested_reply, triage_status(r),
        )])
    return "\ufeff".encode() + buf.getvalue().encode("utf-8")
