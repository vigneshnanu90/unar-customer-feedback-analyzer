"""/api/v1 routes. Thin: authenticate, scope to the caller's workspace, delegate to services."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers import LiveAIDisabled, get_provider
from app.auth import Principal, create_session, current_principal
from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import Workspace
from app.schemas import (
    AnalysisCreate,
    AnalysisOut,
    AnalysisStatusOut,
    DashboardOut,
    ErrorResponse,
    Page,
    ReportOut,
    ReviewOut,
    ReviewPatch,
    SessionOut,
    UploadOut,
    WeekOut,
)
from app.services import analyses as analyses_svc
from app.services import reviews as reviews_svc
from app.services.dashboard import build_dashboard
from app.services.reports import build_report, list_weeks, request_insights
from app.services.uploads import create_upload, get_upload, upload_out

ERRORS: dict[int | str, dict[str, Any]] = {code: {"model": ErrorResponse} for code in (401, 404, 409, 413, 422, 503)}
router = APIRouter(prefix="/api/v1", responses=ERRORS)

DB = Annotated[Session, Depends(get_db)]
Me = Annotated[Principal, Depends(current_principal)]
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)]


def _ai_state() -> tuple[str, str]:
    try:
        provider = get_provider()
        return provider.mode, provider.name
    except LiveAIDisabled:
        return "demo", "fixture"


# ---- Sessions -------------------------------------------------------------------------------------

@router.post("/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED, tags=["sessions"])
def start_session(response: Response, db: DB) -> SessionOut:
    """Create an anonymous demo workspace and set the httpOnly session cookie."""
    workspace, _ = create_session(db, response)
    mode, name = _ai_state()
    return SessionOut(workspace_id=workspace.id, workspace_name=workspace.name, created_at=workspace.created_at,
                      ai_mode=mode, ai_provider=name)  # type: ignore[arg-type]


@router.get("/sessions/me", response_model=SessionOut, tags=["sessions"])
def who_am_i(me: Me, db: DB) -> SessionOut:
    workspace = db.scalar(select(Workspace).where(Workspace.id == me.workspace_id))
    if workspace is None:
        raise ApiError(401, "unauthenticated", "Your workspace no longer exists. Start a new session.")
    mode, name = _ai_state()
    return SessionOut(workspace_id=workspace.id, workspace_name=workspace.name, created_at=workspace.created_at,
                      ai_mode=mode, ai_provider=name)  # type: ignore[arg-type]


# ---- Uploads (A1) ---------------------------------------------------------------------------------

@router.post("/uploads", response_model=UploadOut, status_code=status.HTTP_201_CREATED, tags=["uploads"])
def upload_csv(me: Me, db: DB, file: Annotated[UploadFile, File(description="UTF-8 CSV")]) -> UploadOut:
    """Validate a CSV with review_id,date,platform,rating,review_text and preview valid rows."""
    limit = get_settings().max_upload_bytes
    raw = file.file.read(limit + 1)
    upload = create_upload(db, me, file.filename or "upload.csv", raw)
    return upload_out(db, upload)


@router.get("/uploads/{upload_id}", response_model=UploadOut, tags=["uploads"])
def read_upload(upload_id: str, me: Me, db: DB) -> UploadOut:
    return upload_out(db, get_upload(db, me, upload_id))


# Built-in demo datasets, by name. Only these files can be loaded: the client never supplies a path.
DEMO_DATASETS = {
    "two_weeks": "unar-scenario-two-weeks.csv",
    "previous_week": "unar-scenario-previous-week.csv",
    "current_week": "unar-scenario-current-week.csv",
    "quick": "unar-scenario-quick.csv",
    "multi_aspect": "unar-scenario-multi-aspect.csv",
    "tamil_tanglish": "unar-scenario-tamil-tanglish.csv",
    "urgent": "unar-scenario-urgent.csv",
}
DemoDataset = Literal["standard", "two_weeks", "previous_week", "current_week", "quick", "multi_aspect",
                      "tamil_tanglish", "urgent"]


@router.post("/demo", response_model=AnalysisOut, status_code=status.HTTP_202_ACCEPTED, tags=["uploads"])
def start_demo(me: Me, db: DB, idempotency_key: IdemKey = None, dataset: DemoDataset = "standard") -> AnalysisOut:
    """Load a built-in synthetic demo dataset and start a fixture (demo-mode) analysis. Demo analyses never call a
    paid model and never send email.

    `standard` is the configured demo dataset. The scenario datasets tell one story over two weeks (7–20 Dec
    2026): deliveries improve while packaging complaints rise. `previous_week` and `current_week` are its halves,
    `two_weeks` both together, `quick` a small sample of both, and `multi_aspect`, `tamil_tanglish` and `urgent`
    focused subsets."""
    if idempotency_key:
        existing, _ = _existing_by_key(db, me, idempotency_key)
        if existing is not None:
            return analyses_svc.analysis_out(db, existing)
    settings = get_settings()
    filename = settings.demo_dataset if dataset == "standard" else DEMO_DATASETS[dataset]
    path = settings.samples_dir / filename
    if not path.is_file():
        raise ApiError(503, "demo_unavailable", "The demo dataset is not installed on this server.")
    upload = create_upload(db, me, f"Demo · {filename}", path.read_bytes(), is_demo=True)
    analysis, _ = analyses_svc.create_analysis(db, me, upload.id, idempotency_key)
    return analyses_svc.analysis_out(db, analysis)


def _existing_by_key(db: Session, me: Principal, key: str):
    from app.models import Analysis

    found = db.scalar(select(Analysis).where(Analysis.workspace_id == me.workspace_id,
                                             Analysis.idempotency_key == key))
    return found, found is not None


# ---- Analyses (A2, A5 history) --------------------------------------------------------------------

@router.post("/analyses", response_model=AnalysisOut, status_code=status.HTTP_202_ACCEPTED, tags=["analyses"])
def start_analysis(body: AnalysisCreate, me: Me, db: DB, idempotency_key: IdemKey = None) -> AnalysisOut:
    """Start (or replay) the analysis job for a validated upload."""
    analysis, _ = analyses_svc.create_analysis(db, me, body.upload_id, idempotency_key)
    return analyses_svc.analysis_out(db, analysis)


@router.get("/analyses", response_model=Page[AnalysisOut], tags=["analyses"])
def history(me: Me, db: DB, page: Annotated[int, Query(ge=1)] = 1,
            page_size: Annotated[int, Query(ge=1, le=100)] = 25) -> Page[AnalysisOut]:
    items, total = analyses_svc.list_analyses(db, me, page, page_size)
    return Page[AnalysisOut](items=[analyses_svc.analysis_out(db, a) for a in items], total=total, page=page,
                             page_size=page_size)


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut, tags=["analyses"])
def read_analysis(analysis_id: str, me: Me, db: DB) -> AnalysisOut:
    return analyses_svc.analysis_out(db, analyses_svc.get_analysis(db, me, analysis_id))


@router.get("/analyses/{analysis_id}/status", response_model=AnalysisStatusOut, tags=["analyses"])
def analysis_status(analysis_id: str, me: Me, db: DB) -> AnalysisStatusOut:
    return analyses_svc.status_out(db, analyses_svc.get_analysis(db, me, analysis_id))


@router.post("/analyses/{analysis_id}/retry", response_model=AnalysisOut, status_code=status.HTTP_202_ACCEPTED,
             tags=["analyses"])
def retry_analysis(analysis_id: str, me: Me, db: DB) -> AnalysisOut:
    """Re-queue failed (needs_review) rows only."""
    return analyses_svc.analysis_out(db, analyses_svc.retry_failed(db, me, analysis_id))


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["analyses"])
def delete_analysis(analysis_id: str, me: Me, db: DB) -> Response:
    """Cancel pending work and purge the analysis, its results, reports and source upload."""
    analyses_svc.delete_analysis(db, me, analysis_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Reviews (A3) ---------------------------------------------------------------------------------

@router.get("/analyses/{analysis_id}/reviews", response_model=Page[ReviewOut], tags=["reviews"])
def list_reviews(
    analysis_id: str, me: Me, db: DB,
    q: Annotated[str | None, Query(max_length=200)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    platform: Annotated[list[str], Query()] = [],  # noqa: B006 - FastAPI query list default
    language: Annotated[list[str], Query()] = [],  # noqa: B006
    rating: Annotated[list[int], Query()] = [],  # noqa: B006
    category: Annotated[list[str], Query()] = [],  # noqa: B006
    urgency: Annotated[list[str], Query()] = [],  # noqa: B006
    sentiment: Annotated[list[str], Query()] = [],  # noqa: B006
    status_: Annotated[list[str], Query(alias="status")] = [],  # noqa: B006
    aspect: Annotated[list[str], Query()] = [],  # noqa: B006
    aspect_sentiment: Annotated[list[str], Query()] = [],  # noqa: B006
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ReviewOut]:
    """`aspect` / `aspect_sentiment`: reviews with a matching aspect (for example aspect=packaging and
    aspect_sentiment=negative), independent of the review's primary category."""
    analysis = analyses_svc.get_analysis(db, me, analysis_id)
    filters = reviews_svc.ReviewFilters(q=q, date_from=date_from, date_to=date_to, platform=platform,
                                        language=language, rating=rating, category=category, urgency=urgency,
                                        sentiment=sentiment, status=status_, aspect=aspect,
                                        aspect_sentiment=aspect_sentiment)
    items, total = reviews_svc.list_reviews(db, analysis, filters, page, page_size)
    aspects = reviews_svc.aspects_for(db, items)
    return Page[ReviewOut](items=[reviews_svc.review_out(r, analysis.mode, aspects.get(r.id)) for r in items],
                           total=total, page=page, page_size=page_size)


@router.get("/analyses/{analysis_id}/export", tags=["reviews"],
            responses={200: {"content": {"text/csv": {}}, "description": "UTF-8 BOM CSV"}})
def export_reviews(analysis_id: str, me: Me, db: DB, aspects: bool = False) -> Response:
    """`aspects=true` appends `aspects` and `aspect_evidence` columns; the default layout is unchanged."""
    analysis = analyses_svc.get_analysis(db, me, analysis_id)
    prefix = "unar-demo-fixture" if analysis.mode == "demo" else "unar"
    return Response(
        content=reviews_svc.export_csv(db, analysis, include_aspects=aspects), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{prefix}-{analysis.id[:8]}.csv"'},
    )


@router.get("/reviews/{review_id}", response_model=ReviewOut, tags=["reviews"])
def read_review(review_id: str, me: Me, db: DB) -> ReviewOut:
    row, analysis = reviews_svc.get_review(db, me, review_id)
    return reviews_svc.review_out(row, analysis.mode, reviews_svc.aspects_for(db, [row]).get(row.id))


@router.patch("/reviews/{review_id}", response_model=ReviewOut, tags=["reviews"])
def update_review(review_id: str, body: ReviewPatch, me: Me, db: DB) -> ReviewOut:
    """Resolve or reopen. Never changes urgency or any AI field."""
    row, analysis = reviews_svc.set_resolution(db, me, review_id, body.status)
    return reviews_svc.review_out(row, analysis.mode, reviews_svc.aspects_for(db, [row]).get(row.id))


# ---- Dashboard (A4) and reports (A5) --------------------------------------------------------------

@router.get("/analyses/{analysis_id}/dashboard", response_model=DashboardOut, tags=["dashboard"])
def dashboard(analysis_id: str, me: Me, db: DB, date_from: date | None = None,
              date_to: date | None = None) -> DashboardOut:
    return build_dashboard(db, analyses_svc.get_analysis(db, me, analysis_id), date_from, date_to)


@router.get("/analyses/{analysis_id}/weeks", response_model=list[WeekOut], tags=["reports"])
def report_weeks(analysis_id: str, me: Me, db: DB) -> list[WeekOut]:
    return list_weeks(db, analyses_svc.get_analysis(db, me, analysis_id))


@router.get("/analyses/{analysis_id}/report", response_model=ReportOut, tags=["reports"])
def weekly_report(analysis_id: str, me: Me, db: DB, week_start: date | None = None) -> ReportOut:
    """Weekly report for a Monday–Sunday week (India time). Read-only: never calls a model.

    The verified numbers are recomputed with pandas on every read. `status` says where the AI insights are:
    `not_started` (request them with POST .../report/insights), `pending`, `processing`, `ready`,
    `ai_unavailable` (failed: the numbers are still exact; POST again to retry) or `insufficient_data`."""
    return build_report(db, analyses_svc.get_analysis(db, me, analysis_id), week_start)


@router.post("/analyses/{analysis_id}/report/insights", response_model=ReportOut, status_code=status.HTTP_202_ACCEPTED,
             tags=["reports"])
def request_report_insights(analysis_id: str, me: Me, db: DB, week_start: date | None = None) -> ReportOut:
    """Queue AI insights for the week's current data. Idempotent: repeating it while a job for the same data is
    queued, running or ready changes nothing. Re-queues a failed job (manual retry) or one whose data changed."""
    return request_insights(db, analyses_svc.get_analysis(db, me, analysis_id), week_start)
