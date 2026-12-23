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
    "Report",
    "ReviewResult",
    "Upload",
    "UploadRow",
    "Workspace",
    "WorkspaceSession",
    "new_id",
    "utcnow",
]
