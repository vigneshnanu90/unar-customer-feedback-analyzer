"""/api/v1 customer-intelligence routes: comparison, drill-down, replies, schedules, PDF and Ask Unar.

Thin like `app.routers.api`: authenticate, scope to the caller's workspace, delegate to services.
"""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, Response

from app.routers.api import DB, ERRORS, Me
from app.schemas import (
    AskIn,
    AskOut,
    AspectSummaryOut,
    ComparisonNarrativeOut,
    ComparisonOut,
    EmailPreviewOut,
    ErrorResponse,
    Page,
    RecipientIn,
    ReplyDraftList,
    ReplyDraftOut,
    ReplyEdit,
    ReplyGenerate,
    ReviewOut,
    ScheduleOut,
    ScheduleUpdate,
    SendNowIn,
    VerifyIn,
    WeekOut,
)
from app.services import analyses as analyses_svc
from app.services import replies as replies_svc
from app.services import reviews as reviews_svc
from app.services import schedules as schedules_svc
from app.services.ask import ask
from app.services.aspect_summary import aspect_summary
from app.services.comparison import available_weeks, build_comparison, today_in_india
from app.services.comparison_narrative import get_or_create_narrative
from app.services.digest import build_digest, report_filename
from app.services.feedback import list_pool_reviews
from app.services.metrics import week_start_for
from app.services.pdf_report import render_pdf
from app.services.processing import provider_for_modes

router = APIRouter(prefix="/api/v1", responses={**ERRORS, 429: {"model": ErrorResponse}})

CompareModeQ = Annotated[Literal["latest", "this_week", "custom"], Query(
    description="latest: latest week with reviews vs the calendar week before it; this_week: the current India-time "
                "week vs last week; custom: `week` vs `against`")]


def _scope(db: DB, me: Me, analysis_id: str | None) -> str | None:
    if analysis_id is not None:
        analyses_svc.get_analysis(db, me, analysis_id)  # 404 unless it belongs to the caller's workspace
    return analysis_id


# ---- Week-over-week comparison ------------------------------------------------------------------------------

@router.get("/compare", response_model=ComparisonOut, tags=["compare"])
def compare_weeks(me: Me, db: DB, mode: CompareModeQ = "latest", week: date | None = None,
                  against: date | None = None, analysis_id: str | None = None) -> ComparisonOut:
    """Compare two Monday–Sunday weeks (India time) across the workspace's deduplicated reviews, or within one
    analysis when `analysis_id` is given. Read-only and deterministic: never calls a model."""
    payload = build_comparison(db, me.workspace_id, mode=mode, week=week, against=against,
                               analysis_id=_scope(db, me, analysis_id))
    return ComparisonOut.model_validate(payload)


@router.get("/compare/weeks", response_model=list[WeekOut], tags=["compare"])
def compare_week_options(me: Me, db: DB, analysis_id: str | None = None) -> list[WeekOut]:
    return [WeekOut.model_validate(w) for w in available_weeks(db, me.workspace_id, _scope(db, me, analysis_id))]


@router.post("/compare/narrative", response_model=ComparisonNarrativeOut, tags=["compare"])
def compare_narrative(me: Me, db: DB, mode: CompareModeQ = "latest", week: date | None = None,
                      against: date | None = None, analysis_id: str | None = None) -> ComparisonNarrativeOut:
    """Optional wording for the comparison. Sentences cite metric IDs and contain no numbers; cached per data,
    provider and prompt version, so repeating the request does not call the model again."""
    comparison = build_comparison(db, me.workspace_id, mode=mode, week=week, against=against,
                                  analysis_id=_scope(db, me, analysis_id))
    modes = sorted(set(comparison["current"]["modes"]) | set(comparison["previous"]["modes"]))
    provider = provider_for_modes(modes)
    if provider is None:
        return ComparisonNarrativeOut(status="ai_unavailable", mode="live", provider="unavailable",
                                      fingerprint=comparison["fingerprint"], headline=None, points=[],
                                      generated_at=None)
    return ComparisonNarrativeOut.model_validate(
        get_or_create_narrative(db, me.workspace_id, comparison, provider))


# ---- Drill-down ---------------------------------------------------------------------------------------------

@router.get("/feedback/reviews", response_model=Page[ReviewOut], tags=["compare"])
def feedback_reviews(
    me: Me, db: DB,
    week_start: date | None = None,
    analysis_id: str | None = None,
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
    """The reviews behind a comparison figure, from the same deduplicated pool and week boundaries."""
    filters = reviews_svc.ReviewFilters(q=q, date_from=date_from, date_to=date_to, platform=platform,
                                        language=language, rating=rating, category=category, urgency=urgency,
                                        sentiment=sentiment, status=status_, aspect=aspect,
                                        aspect_sentiment=aspect_sentiment)
    items, total = list_pool_reviews(db, me.workspace_id, filters, week_start=week_start,
                                     analysis_id=_scope(db, me, analysis_id), page=page, page_size=page_size)
    return Page[ReviewOut](items=items, total=total, page=page, page_size=page_size)


# ---- Multilingual reply drafts ------------------------------------------------------------------------------

@router.get("/reviews/{review_id}/replies", response_model=ReplyDraftList, tags=["replies"])
def list_reply_drafts(review_id: str, me: Me, db: DB) -> ReplyDraftList:
    """Reply drafts for one review in English, Tamil and Tanglish. Read-only: never calls a model."""
    return ReplyDraftList.model_validate(replies_svc.list_drafts(db, me, review_id))


@router.post("/reviews/{review_id}/replies", response_model=ReplyDraftOut, tags=["replies"])
def generate_reply_draft(review_id: str, body: ReplyGenerate, me: Me, db: DB) -> ReplyDraftOut:
    """Draft a reply in a language (`original` = the review's own language). Cached: the same request for unchanged
    data returns the stored draft without calling the model; `regenerate` forces a new draft but never touches the
    person's edit. 409 while the same draft is being generated. Drafts are never posted anywhere."""
    return ReplyDraftOut.model_validate(
        replies_svc.generate_draft(db, me, review_id, body.language, regenerate=body.regenerate))


@router.put("/reviews/{review_id}/replies/{language}", response_model=ReplyDraftOut, tags=["replies"])
def edit_reply_draft(review_id: str, language: Literal["English", "Tamil", "Tanglish"], body: ReplyEdit, me: Me,
                     db: DB) -> ReplyDraftOut:
    """Save the person's own version of a draft (null clears it). Kept separately from the generated text."""
    return ReplyDraftOut.model_validate(replies_svc.save_edit(db, me, review_id, language, body.text))


# ---- Aspect analytics ---------------------------------------------------------------------------------------

@router.get("/analyses/{analysis_id}/aspects", response_model=AspectSummaryOut, tags=["dashboard"])
def analysis_aspects(analysis_id: str, me: Me, db: DB, date_from: date | None = None,
                     date_to: date | None = None) -> AspectSummaryOut:
    """Aspect mentions per category with their sentiment. Read-only; computed by pandas from stored aspects."""
    return AspectSummaryOut.model_validate(aspect_summary(
        db, me.workspace_id, analysis_id=_scope(db, me, analysis_id), date_from=date_from, date_to=date_to))


# ---- PDF report ---------------------------------------------------------------------------------------------

PDF_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {"content": {"application/pdf": {}}, "description": "Weekly report PDF"}}


def _pdf(digest: dict) -> Response:
    name = report_filename(digest["week_start"])
    return Response(content=render_pdf(digest), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


def _week(db: DB, me: Me, week_start: date | None, analysis_id: str | None) -> date:
    if week_start is not None:
        return week_start_for(week_start)
    weeks = available_weeks(db, me.workspace_id, analysis_id)
    return weeks[0]["week_start"] if weeks else week_start_for(today_in_india())


@router.get("/analyses/{analysis_id}/report/pdf", tags=["reports"], responses=PDF_RESPONSE)
def analysis_report_pdf(analysis_id: str, me: Me, db: DB, week_start: date | None = None) -> Response:
    """Weekly report of one analysis as a branded PDF (Tamil shaped correctly, fonts embedded). Includes AI
    insights when they are ready for the week; otherwise statistics-only. Never calls a model."""
    scoped = _scope(db, me, analysis_id)
    return _pdf(build_digest(db, me.workspace_id, _week(db, me, week_start, scoped), analysis_id=scoped))


@router.get("/reports/pdf", tags=["reports"], responses=PDF_RESPONSE)
def workspace_report_pdf(me: Me, db: DB, week_start: date | None = None) -> Response:
    """Weekly report across the workspace's deduplicated reviews, as a PDF."""
    return _pdf(build_digest(db, me.workspace_id, _week(db, me, week_start, None)))


# ---- Scheduled email reports --------------------------------------------------------------------------------

@router.get("/schedule", response_model=ScheduleOut, tags=["schedule"])
def read_schedule(me: Me, db: DB) -> ScheduleOut:
    """The workspace's weekly email schedule (off by default) and its delivery history."""
    sched = schedules_svc.get_schedule(db, me.workspace_id)
    assert sched is not None
    return ScheduleOut.model_validate(schedules_svc.schedule_out(db, sched))


@router.put("/schedule", response_model=ScheduleOut, tags=["schedule"])
def update_schedule(body: ScheduleUpdate, me: Me, db: DB) -> ScheduleOut:
    """Change the day, time (India time) or PDF attachment, or turn sending on or off. Turning it on needs a
    verified recipient; automatic sends also need email configured and allowed by the operator."""
    return ScheduleOut.model_validate(schedules_svc.update_schedule(
        db, me, enabled=body.enabled, weekday=body.weekday, send_time=body.send_time, include_pdf=body.include_pdf))


@router.post("/schedule/recipient", response_model=ScheduleOut, tags=["schedule"])
def set_recipient(body: RecipientIn, me: Me, db: DB) -> ScheduleOut:
    """Send a six-digit code to the address. Reports go there only after the code is entered. Rate-limited."""
    return ScheduleOut.model_validate(schedules_svc.request_verification(db, me, body.email))


@router.post("/schedule/recipient/verify", response_model=ScheduleOut, tags=["schedule"])
def verify_recipient(body: VerifyIn, me: Me, db: DB) -> ScheduleOut:
    return ScheduleOut.model_validate(schedules_svc.verify_recipient(db, me, body.code))


@router.delete("/schedule/recipient", response_model=ScheduleOut, tags=["schedule"])
def remove_recipient(me: Me, db: DB) -> ScheduleOut:
    """Forget the recipient and turn the schedule off."""
    return ScheduleOut.model_validate(schedules_svc.remove_recipient(db, me))


@router.post("/schedule/send", response_model=ScheduleOut, status_code=202, tags=["schedule"])
def send_report_now(body: SendNowIn, me: Me, db: DB,
                    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=60)] = None
                    ) -> ScheduleOut:
    """Queue one report email to the verified recipient now (default: the last completed week). Idempotent with
    an Idempotency-Key; rate-limited per day."""
    return ScheduleOut.model_validate(schedules_svc.send_now(db, me, body.week_start, idempotency_key))


@router.get("/schedule/preview", response_model=EmailPreviewOut, tags=["schedule"])
def preview_report_email(me: Me, db: DB, week_start: date | None = None) -> EmailPreviewOut:
    """The report email as it would be sent, without sending anything."""
    return EmailPreviewOut.model_validate(schedules_svc.preview(db, me, week_start))


# ---- Ask Unar -----------------------------------------------------------------------------------------------

@router.post("/ask", response_model=AskOut, tags=["ask"])
def ask_unar(body: AskIn, me: Me, db: DB) -> AskOut:
    """Answer a question about this workspace's feedback from a fixed set of read-only analytics. The model only
    words the answer (no numbers, citing fact IDs); every figure is computed by pandas. Questions are not stored."""
    return AskOut.model_validate(ask(db, me.workspace_id, body.question, _scope(db, me, body.analysis_id)))
