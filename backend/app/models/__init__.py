"""ORM entities. Every tenant-owned row stores workspace_id; every query filters by it."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime | None) -> datetime | None:
    """Timestamps read back from SQLite are naive; every stored timestamp is UTC."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


UUID_LEN = 36


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorkspaceSession(Base):
    """Membership credential: an anonymous session that belongs to exactly one workspace."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Upload(Base):
    __tablename__ = "uploads"
    __table_args__ = (Index("ix_uploads_workspace_created", "workspace_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16))  # validated | rejected
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    excluded_rows: Mapped[int] = mapped_column(Integer, default=0)
    exclusions: Mapped[list] = mapped_column(JSON, default=list)
    extra_columns: Mapped[list] = mapped_column(JSON, default=list)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    rows: Mapped[list["UploadRow"]] = relationship(
        back_populates="upload", cascade="all, delete-orphan", passive_deletes=True, order_by="UploadRow.row_number"
    )


class UploadRow(Base):
    __tablename__ = "upload_rows"
    __table_args__ = (UniqueConstraint("upload_id", "review_id", name="uq_upload_rows_upload_review"),)

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    upload_id: Mapped[str] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    review_id: Mapped[str] = mapped_column(String(64))
    review_date: Mapped[date] = mapped_column(Date)
    platform: Mapped[str] = mapped_column(String(40))
    rating: Mapped[int] = mapped_column(Integer)
    review_text: Mapped[str] = mapped_column(Text)

    upload: Mapped[Upload] = relationship(back_populates="rows")


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        UniqueConstraint("workspace_id", "idempotency_key", name="uq_analyses_workspace_idem"),
        Index("ix_analyses_workspace_created", "workspace_id", "created_at"),
        Index("ix_analyses_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    upload_id: Mapped[str] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"), unique=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    mode: Mapped[str] = mapped_column(String(8))  # demo | live
    provider: Mapped[str] = mapped_column(String(32))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    total: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    upload: Mapped[Upload] = relationship()


class ReviewResult(Base):
    __tablename__ = "review_results"
    __table_args__ = (
        UniqueConstraint("analysis_id", "review_id", name="uq_review_results_analysis_review"),
        Index("ix_review_results_analysis_state", "analysis_id", "state"),
        Index("ix_review_results_analysis_urgency", "analysis_id", "urgency"),
        Index("ix_review_results_workspace", "workspace_id"),
    )

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"))
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    row_number: Mapped[int] = mapped_column(Integer)
    # Source fields (validated input, denormalized for filtering and export)
    review_id: Mapped[str] = mapped_column(String(64))
    review_date: Mapped[date] = mapped_column(Date)
    platform: Mapped[str] = mapped_column(String(40))
    rating: Mapped[int] = mapped_column(Integer)
    review_text: Mapped[str] = mapped_column(Text)
    # Processing checkpoint
    state: Mapped[str] = mapped_column(String(12), default="pending")  # pending | processing | done | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Fencing token of the worker claim that currently owns the row; every result write and lease renewal must match it.
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Chain 1 output (validated)
    sentiment: Mapped[str | None] = mapped_column(String(10), nullable=True)
    category: Mapped[str | None] = mapped_column(String(16), nullable=True)
    urgency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Human triage
    resolution: Mapped[str] = mapped_column(String(10), default="open")  # open | resolved
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Version of the aspect analysis stored for this row in review_aspects. NULL: classified before aspects existed
    # (or not classified yet), so "no aspects" must not be read as "no aspects mentioned".
    aspect_version: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ReviewAspect(Base):
    """One aspect (category + sentiment + verbatim evidence) of a classified review. At most one per category."""

    __tablename__ = "review_aspects"
    __table_args__ = (
        UniqueConstraint("review_result_id", "category", name="uq_review_aspects_review_category"),
        Index("ix_review_aspects_analysis_category", "analysis_id", "category"),
    )

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"))
    review_result_id: Mapped[str] = mapped_column(ForeignKey("review_results.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(16))
    sentiment: Mapped[str] = mapped_column(String(10))
    evidence: Mapped[str] = mapped_column(Text)


class ReplyDraft(Base):
    """A suggested reply in one language for one review: the generated text and, separately, the human edit.

    Regenerating replaces `generated_text` only; `edited_text` is never overwritten by the system.
    """

    __tablename__ = "reply_drafts"
    __table_args__ = (UniqueConstraint("review_result_id", "language", name="uq_reply_drafts_review_language"),)

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    review_result_id: Mapped[str] = mapped_column(ForeignKey("review_results.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(10))  # English | Tamil | Tanglish
    status: Mapped[str] = mapped_column(String(12), default="processing")  # processing | ready | failed
    generated_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mode: Mapped[str | None] = mapped_column(String(8), nullable=True)
    prompt_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(32), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ComparisonNarrative(Base):
    """Cached AI wording for one week-over-week comparison input (metric table fingerprint). Holds no numbers."""

    __tablename__ = "comparison_narratives"
    __table_args__ = (UniqueConstraint("workspace_id", "fingerprint", name="uq_comparison_narratives_ws_fp"),)

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(8))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReportSchedule(Base):
    """The workspace's weekly email report settings. Disabled by default; sends only to a verified recipient."""

    __tablename__ = "report_schedules"

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    recipient: Mapped[str | None] = mapped_column(String(254), nullable=True)
    recipient_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_failures: Mapped[int] = mapped_column(Integer, default=0)
    verification_sends: Mapped[int] = mapped_column(Integer, default=0)  # within the current rate-limit window
    verification_window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    weekday: Mapped[int] = mapped_column(Integer, default=0)  # 0 = Monday
    send_time: Mapped[str] = mapped_column(String(5), default="09:00")  # HH:MM in `timezone`
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    include_pdf: Mapped[bool] = mapped_column(Boolean, default=True)
    sections: Mapped[dict] = mapped_column(JSON, default=dict)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReportDelivery(Base):
    """One email of one week's report. `dedupe_key` is unique per schedule: `scheduled:<week>` for the automatic
    send (so a week is never queued twice, however many workers tick) or `manual:<client key>` for "send now"."""

    __tablename__ = "report_deliveries"
    __table_args__ = (
        UniqueConstraint("schedule_id", "dedupe_key", name="uq_report_deliveries_schedule_dedupe"),
        Index("ix_report_deliveries_status_next", "status", "next_attempt_at"),
    )

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    schedule_id: Mapped[str] = mapped_column(ForeignKey("report_schedules.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16), default="scheduled")  # scheduled | manual | verification
    dedupe_key: Mapped[str] = mapped_column(String(80))
    # pending | processing | delivered | failed | no_data | unknown (outcome not known: not retried automatically)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    recipient: Mapped[str] = mapped_column(String(254))
    provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Report(Base):
    """One weekly-insights job and its cached result per (analysis, week).

    `fingerprint` identifies chain 2's input (provider/model and the analysed reviews); `prompt_version` the
    prompt and schema. A row is reused only while both match the current data. Numbers are never stored here.
    """

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("analysis_id", "week_start", name="uq_reports_analysis_week"),
        Index("ix_reports_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(UUID_LEN), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # prose once ready
    # pending | processing | ready | failed. Server default "ready" backfills rows cached before report jobs existed.
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="ready")
    prompt_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # worker claims of this job
    last_error: Mapped[str | None] = mapped_column(String(32), nullable=True)
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


__all__ = [
    "Analysis",
    "Base",
    "ComparisonNarrative",
    "ReplyDraft",
    "Report",
    "ReportDelivery",
    "ReportSchedule",
    "ReviewAspect",
    "ReviewResult",
    "Upload",
    "UploadRow",
    "Workspace",
    "WorkspaceSession",
    "as_utc",
    "new_id",
    "utcnow",
]
