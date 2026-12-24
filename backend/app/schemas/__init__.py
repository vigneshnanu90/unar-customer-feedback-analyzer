"""Public request/response schemas for /api/v1 (source of contracts/openapi.json)."""

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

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


class AspectOut(BaseModel):
    category: str
    sentiment: str
    evidence: str = Field(description="Verbatim quote from the review text")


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
    aspects: list[AspectOut] = Field(default_factory=list)
    aspects_analysed: bool = Field(
        default=False, description="False: classified before aspect analysis existed, so no aspects were looked for")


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


class CoverageGroup(BaseModel):
    """Reviews of one category that no complaint theme cites. Counted from stored rows (pandas), never by a model."""

    category: str
    urgency: str = Field(description="`high` for critical complaints; otherwise the group mixes medium and low")
    count: int = Field(description="Uncited reviews in this group, open and resolved")
    open: int
    resolved: int
    open_review_ids: list[str] = Field(description="Up to 10 open review IDs, oldest row first; open covers the rest")


class ReportCoverage(BaseModel):
    """How completely the AI themes account for the week's complaints. Deterministic, recomputed on every read,
    so a cached report never hides a complaint added or reopened later."""

    high_total: int = Field(description="Analysed HIGH-urgency reviews in the week (equals verified.high_urgency)")
    high_in_themes: int = Field(description="HIGH reviews cited by at least one complaint theme")
    high_uncited_open: int
    high_uncited_resolved: int
    critical: list[CoverageGroup] = Field(description="Uncited HIGH reviews with at least one still open, by category")
    other: list[CoverageGroup] = Field(description="Uncited open negative or actionable reviews that are not HIGH")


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
    coverage: ReportCoverage | None = Field(
        default=None, description="Complaints the themes do not cite (deterministic). Absent only from older servers")
    message: str | None
    generated_at: datetime


# ---- Week-over-week comparison -------------------------------------------------------------------------------

Assessment = Literal["improved", "deteriorated", "unchanged", "changed", "new", "no_previous_data", "no_current_data"]


class MetricDelta(BaseModel):
    id: str
    label: str
    kind: Literal["count", "rate", "mean"]
    polarity: Literal["higher_better", "lower_better", "neutral"]
    unit: Literal["reviews", "pp", "stars"] = Field(description="Unit of `change`: pp = percentage points")
    current: float | None
    previous: float | None
    current_count: int | None = Field(description="Numerator of a rate")
    previous_count: int | None
    current_denominator: int
    previous_denominator: int
    change: float | None = Field(description="current − previous; null when either side has no data")
    relative_change_pct: float | None = Field(
        description="Counts and mean rating only: change / previous × 100; null when previous is 0 or missing")
    direction: Literal["up", "down", "flat", "none"]
    assessment: Assessment
    low_sample: bool


class DistributionDelta(BaseModel):
    key: str
    current_count: int
    previous_count: int
    current_pct: float | None
    previous_pct: float | None
    change_count: int
    change_pp: float | None


class CompareWeek(BaseModel):
    week_start: date
    week_end: date
    label: str
    uploaded: int
    analysed: int
    failed: int
    pending: int
    modes: list[str]


class CompareScope(BaseModel):
    kind: Literal["workspace", "analysis"]
    analysis_id: str | None
    analyses: int
    dedupe_policy: str
    duplicates_removed: int


class CategoryVerdict(BaseModel):
    most_improved: str | None
    most_deteriorated: str | None
    reason: Literal["insufficient_data", "no_change"] | None
    basis: Literal["complaint_share"]
    min_sample: int


class AspectComparison(BaseModel):
    current_covered: int = Field(description="Analysed reviews whose aspects were analysed (the denominator)")
    previous_covered: int
    negative_mentions: list[DistributionDelta]


class ComparisonOut(BaseModel):
    mode: Literal["latest", "this_week", "custom"]
    timezone: str
    scope: CompareScope
    current: CompareWeek
    previous: CompareWeek
    metrics: list[MetricDelta]
    sentiment: list[DistributionDelta]
    category: list[DistributionDelta]
    urgency: list[DistributionDelta]
    language: list[DistributionDelta]
    platform: list[DistributionDelta]
    categories: list[DistributionDelta] = Field(description="Complaint share: negative reviews per primary category")
    category_verdict: CategoryVerdict
    aspects: AspectComparison
    warnings: list[str]
    fingerprint: str


class NarrativePointOut(BaseModel):
    text: str
    metric_ids: list[str]


class ComparisonNarrativeOut(BaseModel):
    status: Literal["ready", "ai_unavailable", "insufficient_data"]
    mode: Literal["demo", "live"]
    provider: str
    fingerprint: str
    headline: str | None
    points: list[NarrativePointOut]
    generated_at: datetime | None


# ---- Multilingual reply drafts --------------------------------------------------------------------------------

ReplyLanguageIn = Literal["English", "Tamil", "Tanglish", "original"]


class ReplyDraftOut(BaseModel):
    language: Literal["English", "Tamil", "Tanglish"]
    status: Literal["not_generated", "processing", "ready", "failed"]
    generated_text: str | None
    edited_text: str | None = Field(description="The person's own version; never overwritten by regeneration")
    text: str | None = Field(description="What to copy: the edit if there is one, else the generated draft")
    is_edited: bool
    stale: bool = Field(description="The review, its classification, the provider or the prompt changed since this "
                                    "draft was generated")
    provider: str | None
    mode: Literal["demo", "live"] | None
    generated_at: datetime | None
    edited_at: datetime | None
    last_error: str | None


class ReplyDraftList(BaseModel):
    review_id: str
    original_language: str | None
    ai_available: bool
    mode: Literal["demo", "live"] | None
    items: list[ReplyDraftOut]


class ReplyGenerate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: ReplyLanguageIn = "original"
    regenerate: bool = False


class ReplyEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(default=None, max_length=2000, description="null clears the edit")


# ---- Aspect analytics -----------------------------------------------------------------------------------------

class AspectCategoryOut(BaseModel):
    category: str
    mentions: int
    positive: int
    neutral: int
    negative: int
    mention_pct: float | None = Field(description="mentions / covered × 100")
    negative_pct: float | None = Field(description="negative mentions / covered × 100")


class AspectSummaryOut(BaseModel):
    analysis_id: str | None
    date_from: date | None
    date_to: date | None
    analysed: int
    covered: int = Field(description="Analysed reviews whose aspects were analysed: the denominator")
    not_covered: int = Field(description="Analysed before aspect analysis existed; not reprocessed automatically")
    multi_aspect_reviews: int
    categories: list[AspectCategoryOut]
    denominator: str


# ---- Scheduled email reports ----------------------------------------------------------------------------------

DeliveryStatus = Literal["pending", "processing", "delivered", "failed", "no_data", "skipped", "cancelled", "unknown"]


class DeliveryOut(BaseModel):
    id: str
    kind: Literal["scheduled", "manual", "verification"]
    week_start: date
    status: DeliveryStatus
    recipient_masked: str | None
    attempts: int
    last_error: str | None = Field(description="Short error code only, never server output or credentials")
    created_at: datetime
    delivered_at: datetime | None


class ScheduleOut(BaseModel):
    enabled: bool
    active: bool = Field(description="Will actually send: enabled, verified, and email configured and allowed")
    blocking_reasons: list[Literal["email_not_configured", "scheduled_delivery_off", "recipient_not_verified",
                                   "schedule_disabled"]]
    recipient: str | None
    recipient_masked: str | None
    recipient_verified: bool
    verification_pending: bool
    weekday: int = Field(description="0 = Monday")
    send_time: str
    timezone: str
    include_pdf: bool
    next_run_at: datetime | None
    email_provider: Literal["disabled", "capture", "smtp"]
    scheduled_delivery_allowed: bool
    history: list[DeliveryOut]


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    send_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    include_pdf: bool | None = None


class RecipientIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^\s*\d{6}\s*$")


class SendNowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    week_start: date | None = None


class EmailPreviewOut(BaseModel):
    week_start: date
    subject: str
    text: str
    html: str = Field(description="Self-contained HTML; show it in a sandboxed iframe")
    statistics_only: bool
    is_demo: bool
    has_data: bool


# ---- Ask Unar -------------------------------------------------------------------------------------------------

AskIntent = Literal["sentiment_summary", "top_complaints", "top_praises", "urgency_summary", "category_breakdown",
                    "platform_comparison", "week_comparison", "aspect_summary", "review_search", "language_breakdown"]


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=300)
    analysis_id: str | None = Field(default=None, max_length=36)


class AskFact(BaseModel):
    id: str
    label: str
    value: float | None
    display: str = Field(description="The verified figure, formatted (computed by pandas)")


class AskWordingOut(BaseModel):
    text: str = Field(description="Model wording: contains no numbers; the figures are in `facts`")
    fact_ids: list[str]
    mode: Literal["demo", "live"]
    provider: str


class AskReview(BaseModel):
    id: str
    review_id: str
    date: date
    platform: str
    rating: int
    sentiment: str | None
    category: str | None
    urgency: str | None
    language: str | None
    excerpt: str


class AskSlots(BaseModel):
    week: Literal["latest", "this", "last", "all", "date"]
    week_date: date | None
    platforms: list[str]
    categories: list[str]
    languages: list[str]
    sentiment: str | None
    search: str | None


class AskOut(BaseModel):
    question: str
    intent: AskIntent | None
    status: Literal["answered", "no_data", "unsupported"]
    period: str | None
    slots: AskSlots
    answer: str = Field(description="Deterministic answer with the verified figures")
    facts: list[AskFact]
    wording: AskWordingOut | None
    reviews: list[AskReview]
    drilldown: dict[str, Any] | None = Field(description="Review filters to open the matching reviews (no text)")
    suggestions: list[str]
