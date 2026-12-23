"""Public request/response schemas for /api/v1 (source of contracts/openapi.json)."""

from datetime import date, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

AnalysisStatusName = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]
RowState = Literal["pending", "processing", "done", "failed"]
TriageStatus = Literal["open", "resolved", "needs_review", "pending"]


class ErrorDetail(BaseModel):
    row: int | None = None
    field: str | None = None
    code: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorBody


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class SessionOut(BaseModel):
    workspace_id: str
    workspace_name: str
    created_at: datetime
    ai_mode: Literal["demo", "live"]
    ai_provider: str


class ExclusionReason(BaseModel):
    code: str
    message: str


class Exclusion(BaseModel):
    row: int
    review_id: str | None
    reasons: list[ExclusionReason]


class PreviewRow(BaseModel):
    row: int
    review_id: str
    date: date
    platform: str
    rating: int
    review_text: str


class UploadOut(BaseModel):
    id: str
    filename: str
    status: Literal["validated", "rejected"]
    total_rows: int
    valid_rows: int
    excluded_rows: int
    preview: list[PreviewRow]
    exclusions: list[Exclusion]
    extra_columns: list[str]
    is_demo: bool
    analysis_id: str | None
    created_at: datetime


class AnalysisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    upload_id: str = Field(min_length=1, max_length=36)


class AnalysisOut(BaseModel):
    id: str
    upload_id: str
    filename: str
    status: AnalysisStatusName
    mode: Literal["demo", "live"]
    provider: str
    is_demo: bool
    total: int
    done: int
    failed: int
    pending: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class AnalysisStatusOut(BaseModel):
    id: str
    status: AnalysisStatusName
    total: int
    done: int
    failed: int
    pending: int
    processing: int
    progress: float = Field(description="(done + failed) / total, 0–1")
    reconciled: bool = Field(description="done + failed + pending + processing == total")


class ReviewOut(BaseModel):
    id: str
    analysis_id: str
    review_id: str
    row: int
    date: date
    platform: str
    rating: int
    review_text: str
    state: RowState
    sentiment: str | None
    category: str | None
    urgency: str | None
    language: str | None
    summary: str | None
    suggested_reply: str | None
    status: TriageStatus
    attempts: int
    last_error: str | None
    resolved_at: datetime | None
    mode: Literal["demo", "live"]


class ReviewPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "resolved"]


class Bucket(BaseModel):
    key: str
    count: int
    pct: float | None = Field(description="count / denominator × 100, rounded to 1 decimal; null when denominator is 0")


class DailyPoint(BaseModel):
    date: date
    total: int
    positive: int
    neutral: int
    negative: int
    high: int


class MeanRating(BaseModel):
    value: float | None
    denominator: int
    label: str


class Totals(BaseModel):
    uploaded: int
    analysed: int
    failed: int
    pending: int


class UrgentCounts(BaseModel):
    high_total: int
    high_open: int
    high_resolved: int


class DashboardOut(BaseModel):
    analysis_id: str
    mode: Literal["demo", "live"]
    status: AnalysisStatusName
    date_from: date | None
    date_to: date | None
    totals: Totals
    mean_rating: MeanRating
    negative_share: Bucket
    sentiment: list[Bucket]
    category: list[Bucket]
    platform: list[Bucket]
    language: list[Bucket]
    urgency: list[Bucket]
    daily: list[DailyPoint]
    urgent: UrgentCounts
    denominators: dict[str, str]


class WeekOut(BaseModel):
    week_start: date
    week_end: date
    reviews: int
    analysed: int


class ReportTheme(BaseModel):
    title: str
    explanation: str
    review_ids: list[str]
    count: int = Field(description="Distinct supporting reviews, computed from stored rows")
    share_pct: float | None = Field(description="count / denominator × 100 (pandas)")


class ReportAction(BaseModel):
    action: str
    rationale: str
    review_ids: list[str]


class VerifiedNumbers(BaseModel):
    reviews: int
    analysed: int
    failed: int
    pending: int
    mean_rating: float | None
    positive: int
    neutral: int
    negative: int
    positive_pct: float | None
    negative_pct: float | None
    high_urgency: int
    high_open: int
    by_category_negative: list[Bucket]
    by_platform: list[Bucket]


class ReportOut(BaseModel):
    analysis_id: str
    week_start: date
    week_end: date
    timezone: str
    # Insights state. The verified numbers are always present and exact, whatever this says.
    status: Literal["not_started", "pending", "processing", "ready", "insufficient_data", "ai_unavailable"]
    mode: Literal["demo", "live"]
    provider: str
    verified: VerifiedNumbers
    complaints: list[ReportTheme]
    praises: list[ReportTheme]
    actions: list[ReportAction]
    message: str | None
    generated_at: datetime
