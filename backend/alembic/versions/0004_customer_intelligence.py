"""Customer intelligence: review aspects, multilingual reply drafts, comparison narratives, scheduled email reports.

Revision ID: 0004_customer_intelligence
Revises: 0003_report_jobs
Create Date: 2026-12-23

Operational compatibility
- Purely additive: four new tables and one nullable column. No existing row is rewritten.
- `review_results.aspect_version` stays NULL for every review classified before this release. NULL means "aspects
  were not analysed", which the API reports as such; historical reviews are never reprocessed automatically.
- `report_schedules` rows are created on demand and are disabled by default, so upgrading never starts sending email.
- Downgrade drops the new tables (losing aspects, reply drafts, cached comparison wording and schedules) and the
  column. Reviews, analyses and weekly reports are untouched.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_customer_intelligence"
down_revision = "0003_report_jobs"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
ID = sa.String(36)


def _fk(column: str, target: str) -> sa.Column:
    return sa.Column(column, ID, sa.ForeignKey(target, ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    with op.batch_alter_table("review_results") as batch:
        batch.add_column(sa.Column("aspect_version", sa.Integer(), nullable=True))

    op.create_table(
        "review_aspects",
        sa.Column("id", ID, primary_key=True),
        _fk("workspace_id", "workspaces.id"),
        _fk("analysis_id", "analyses.id"),
        _fk("review_result_id", "review_results.id"),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("sentiment", sa.String(10), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.UniqueConstraint("review_result_id", "category", name="uq_review_aspects_review_category"),
    )
    op.create_index("ix_review_aspects_workspace_id", "review_aspects", ["workspace_id"])
    op.create_index("ix_review_aspects_review_result_id", "review_aspects", ["review_result_id"])
    op.create_index("ix_review_aspects_analysis_category", "review_aspects", ["analysis_id", "category"])

    op.create_table(
        "reply_drafts",
        sa.Column("id", ID, primary_key=True),
        _fk("workspace_id", "workspaces.id"),
        _fk("review_result_id", "review_results.id"),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="processing"),
        sa.Column("generated_text", sa.Text(), nullable=True),
        sa.Column("edited_text", sa.Text(), nullable=True),
        sa.Column("fingerprint", sa.String(64), nullable=True),
        sa.Column("provider", sa.String(64), nullable=True),
        sa.Column("mode", sa.String(8), nullable=True),
        sa.Column("prompt_version", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.String(32), nullable=True),
        sa.Column("started_at", TS, nullable=True),
        sa.Column("generated_at", TS, nullable=True),
        sa.Column("edited_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("review_result_id", "language", name="uq_reply_drafts_review_language"),
    )
    op.create_index("ix_reply_drafts_workspace_id", "reply_drafts", ["workspace_id"])
    op.create_index("ix_reply_drafts_review_result_id", "reply_drafts", ["review_result_id"])

    op.create_table(
        "comparison_narratives",
        sa.Column("id", ID, primary_key=True),
        _fk("workspace_id", "workspaces.id"),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("workspace_id", "fingerprint", name="uq_comparison_narratives_ws_fp"),
    )
    op.create_index("ix_comparison_narratives_workspace_id", "comparison_narratives", ["workspace_id"])

    op.create_table(
        "report_schedules",
        sa.Column("id", ID, primary_key=True),
        sa.Column("workspace_id", ID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False,
                  unique=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("recipient", sa.String(254), nullable=True),
        sa.Column("recipient_verified_at", TS, nullable=True),
        sa.Column("verification_code_hash", sa.String(64), nullable=True),
        sa.Column("verification_expires_at", TS, nullable=True),
        sa.Column("verification_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verification_sends", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verification_window_start", TS, nullable=True),
        sa.Column("weekday", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("send_time", sa.String(5), nullable=False, server_default="09:00"),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("include_pdf", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.Column("next_run_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )

    op.create_table(
        "report_deliveries",
        sa.Column("id", ID, primary_key=True),
        _fk("schedule_id", "report_schedules.id"),
        _fk("workspace_id", "workspaces.id"),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="scheduled"),
        sa.Column("dedupe_key", sa.String(80), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("recipient", sa.String(254), nullable=False),
        sa.Column("provider", sa.String(16), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("claim_token", sa.String(36), nullable=True),
        sa.Column("lease_expires_at", TS, nullable=True),
        sa.Column("next_attempt_at", TS, nullable=True),
        sa.Column("last_error", sa.String(32), nullable=True),
        sa.Column("message_id", sa.String(255), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("attempted_at", TS, nullable=True),
        sa.Column("delivered_at", TS, nullable=True),
        sa.UniqueConstraint("schedule_id", "dedupe_key", name="uq_report_deliveries_schedule_dedupe"),
    )
    op.create_index("ix_report_deliveries_schedule_id", "report_deliveries", ["schedule_id"])
    op.create_index("ix_report_deliveries_workspace_id", "report_deliveries", ["workspace_id"])
    op.create_index("ix_report_deliveries_status_next", "report_deliveries", ["status", "next_attempt_at"])


def downgrade() -> None:
    op.drop_table("report_deliveries")
    op.drop_table("report_schedules")
    op.drop_table("comparison_narratives")
    op.drop_table("reply_drafts")
    op.drop_table("review_aspects")
    with op.batch_alter_table("review_results") as batch:
        batch.drop_column("aspect_version")
