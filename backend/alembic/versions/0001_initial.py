"""Initial schema: workspaces, sessions, uploads, analyses, results, reports.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

ID = sa.String(36)
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", ID, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "sessions",
        sa.Column("id", ID, primary_key=True),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("last_seen_at", TS, nullable=False),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("revoked_at", TS, nullable=True),
    )
    op.create_index("ix_sessions_workspace_id", "sessions", ["workspace_id"])

    op.create_table(
        "uploads",
        sa.Column("id", ID, primary_key=True),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("total_rows", sa.Integer, nullable=False),
        sa.Column("valid_rows", sa.Integer, nullable=False),
        sa.Column("excluded_rows", sa.Integer, nullable=False),
        sa.Column("exclusions", sa.JSON, nullable=False),
        sa.Column("extra_columns", sa.JSON, nullable=False),
        sa.Column("is_demo", sa.Boolean, nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_uploads_workspace_created", "uploads", ["workspace_id", "created_at"])

    op.create_table(
        "upload_rows",
        sa.Column("id", ID, primary_key=True),
        sa.Column("upload_id", ID, sa.ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("row_number", sa.Integer, nullable=False),
        sa.Column("review_id", sa.String(64), nullable=False),
        sa.Column("review_date", sa.Date, nullable=False),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("rating", sa.Integer, nullable=False),
        sa.Column("review_text", sa.Text, nullable=False),
        sa.UniqueConstraint("upload_id", "review_id", name="uq_upload_rows_upload_review"),
    )
    op.create_index("ix_upload_rows_upload_id", "upload_rows", ["upload_id"])
    op.create_index("ix_upload_rows_workspace_id", "upload_rows", ["workspace_id"])

    op.create_table(
        "analyses",
        sa.Column("id", ID, primary_key=True),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("upload_id", ID, sa.ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(100), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("is_demo", sa.Boolean, nullable=False),
        sa.Column("total", sa.Integer, nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("started_at", TS, nullable=True),
        sa.Column("finished_at", TS, nullable=True),
        sa.UniqueConstraint("workspace_id", "idempotency_key", name="uq_analyses_workspace_idem"),
    )
    op.create_index("ix_analyses_workspace_created", "analyses", ["workspace_id", "created_at"])
    op.create_index("ix_analyses_status", "analyses", ["status"])

    op.create_table(
        "review_results",
        sa.Column("id", ID, primary_key=True),
        sa.Column("analysis_id", ID, sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("row_number", sa.Integer, nullable=False),
        sa.Column("review_id", sa.String(64), nullable=False),
        sa.Column("review_date", sa.Date, nullable=False),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("rating", sa.Integer, nullable=False),
        sa.Column("review_text", sa.Text, nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("last_error", sa.String(32), nullable=True),
        sa.Column("lease_expires_at", TS, nullable=True),
        sa.Column("processed_at", TS, nullable=True),
        sa.Column("sentiment", sa.String(10), nullable=True),
        sa.Column("category", sa.String(16), nullable=True),
        sa.Column("urgency", sa.String(8), nullable=True),
        sa.Column("language", sa.String(10), nullable=True),
        sa.Column("summary", sa.Text, nullable=True),
        sa.Column("suggested_reply", sa.Text, nullable=True),
        sa.Column("resolution", sa.String(10), nullable=False),
        sa.Column("resolved_at", TS, nullable=True),
        sa.UniqueConstraint("analysis_id", "review_id", name="uq_review_results_analysis_review"),
    )
    op.create_index("ix_review_results_analysis_state", "review_results", ["analysis_id", "state"])
    op.create_index("ix_review_results_analysis_urgency", "review_results", ["analysis_id", "urgency"])
    op.create_index("ix_review_results_workspace", "review_results", ["workspace_id"])

    op.create_table(
        "reports",
        sa.Column("id", ID, primary_key=True),
        sa.Column("analysis_id", ID, sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_start", sa.Date, nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("analysis_id", "week_start", name="uq_reports_analysis_week"),
    )
    op.create_index("ix_reports_analysis_id", "reports", ["analysis_id"])
    op.create_index("ix_reports_workspace_id", "reports", ["workspace_id"])


def downgrade() -> None:
    for table in ("reports", "review_results", "analyses", "upload_rows", "uploads", "sessions", "workspaces"):
        op.drop_table(table)
