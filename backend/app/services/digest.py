"""The weekly digest: one verified data set for the PDF report and the scheduled email.

Every number comes from the comparison engine (pandas over the deduplicated pool). AI prose (complaints, praises,
actions) is included only when a weekly-insights job for the same data is `ready`; otherwise the digest is
statistics-only and says so. Building a digest never calls a model.
"""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Analysis, ReviewResult, utcnow
from app.services.aspect_summary import aspect_summary
from app.services.comparison import TZ, build_comparison
from app.services.metrics import week_start_for
from app.services.reports import build_report

URGENT_LIMIT = 8
EXCERPT = 220


def _excerpt(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT else text[: EXCERPT - 1].rsplit(" ", 1)[0] + "…"


def _insights_analysis(db: Session, workspace_id: str, analysis_id: str | None, week_start: date) -> Analysis | None:
    """The analysis whose weekly insights describe this week: the given one, else the newest with rows in it."""
    if analysis_id is not None:
        return db.scalar(select(Analysis).where(Analysis.id == analysis_id, Analysis.workspace_id == workspace_id))
    return db.scalar(
        select(Analysis).join(ReviewResult, ReviewResult.analysis_id == Analysis.id)
        .where(Analysis.workspace_id == workspace_id, ReviewResult.workspace_id == workspace_id,
               ReviewResult.review_date >= week_start, ReviewResult.review_date <= week_start + timedelta(days=6))
        .order_by(Analysis.created_at.desc(), Analysis.id.desc()).limit(1))


def _urgent(db: Session, workspace_id: str, comparison: dict[str, Any], analysis_id: str | None,
            week_start: date) -> list[dict[str, Any]]:
    from app.services.feedback import list_pool_reviews
    from app.services.reviews import ReviewFilters

    items, _ = list_pool_reviews(db, workspace_id, ReviewFilters(urgency=["high"], status=["open"]),
                                     week_start=week_start, analysis_id=analysis_id, page=1, page_size=URGENT_LIMIT)
    return [{"review_id": i.review_id, "date": i.date, "platform": i.platform, "rating": i.rating,
             "language": i.language, "category": i.category, "summary": i.summary,
             "excerpt": _excerpt(i.review_text)} for i in items]


def build_digest(db: Session, workspace_id: str, week_start: date, *, analysis_id: str | None = None,
                 include_insights: bool = True) -> dict[str, Any]:
    week_start = week_start_for(week_start)
    comparison = build_comparison(db, workspace_id, mode="custom", week=week_start,
                                  against=week_start - timedelta(days=7), analysis_id=analysis_id)
    insights: dict[str, Any] | None = None
    insights_status = "not_requested"
    if include_insights:
        source = _insights_analysis(db, workspace_id, analysis_id, week_start)
        if source is not None:
            report = build_report(db, source, week_start)
            insights_status = report.status
            if report.status == "ready":
                insights = {"complaints": [t.model_dump() for t in report.complaints],
                            "praises": [t.model_dump() for t in report.praises],
                            "actions": [a.model_dump() for a in report.actions],
                            "coverage": report.coverage.model_dump() if report.coverage else None,
                            "analysis_id": source.id, "provider": report.provider, "mode": report.mode}
        else:
            insights_status = "insufficient_data"
    modes = sorted(set(comparison["current"]["modes"]) | set(comparison["previous"]["modes"]))
    return {
        "week_start": week_start, "week_end": week_start + timedelta(days=6), "timezone": "Asia/Kolkata",
        "label": comparison["current"]["label"], "scope": comparison["scope"], "comparison": comparison,
        "aspects": aspect_summary(db, workspace_id, analysis_id=analysis_id, date_from=week_start,
                                  date_to=week_start + timedelta(days=6)),
        "urgent": _urgent(db, workspace_id, comparison, analysis_id, week_start),
        "insights": insights, "insights_status": insights_status,
        "statistics_only": insights is None, "modes": modes, "is_demo": "demo" in modes,
        "generated_at": utcnow().astimezone(TZ),
    }


def report_filename(week_start: date) -> str:
    """Only a date goes into the name, so it is always safe in a Content-Disposition header and on any disk."""
    return f"Unar-Weekly-Report-{week_start.isoformat()}.pdf"
