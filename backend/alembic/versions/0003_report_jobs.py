"""Weekly insights become background jobs: status, fenced claim and retry bookkeeping on `reports`.

Revision ID: 0003_report_jobs
Revises: 0002_review_claim_token
Create Date: 2026-12-23

Operational compatibility
- Every existing `reports` row was a successful cached result, so it is marked `ready` with prompt version 1
  (the current prompt). Its fingerprint formula is unchanged, so those cached insights are still reused.
- `payload` becomes nullable: a queued or failed job has no prose yet.
- Downgrade first deletes rows without prose (queued, processing or failed jobs, which the old code cannot show),
  then restores the NOT NULL constraint and drops the new columns.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_report_jobs"
down_revision = "0002_review_claim_token"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table("reports") as batch:
        batch.add_column(sa.Column("status", sa.String(16), nullable=False, server_default="ready"))
        batch.add_column(sa.Column("prompt_version", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("claim_token", sa.String(36), nullable=True))
        batch.add_column(sa.Column("lease_expires_at", TS, nullable=True))
        batch.add_column(sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("last_error", sa.String(32), nullable=True))
        batch.add_column(sa.Column("requested_at", TS, nullable=True))
        batch.add_column(sa.Column("finished_at", TS, nullable=True))
        batch.alter_column("payload", existing_type=sa.JSON(), nullable=True)
    op.create_index("ix_reports_status", "reports", ["status"])


def downgrade() -> None:
    op.execute("DELETE FROM reports WHERE payload IS NULL OR status <> 'ready'")
    op.drop_index("ix_reports_status", table_name="reports")
    with op.batch_alter_table("reports") as batch:
        batch.alter_column("payload", existing_type=sa.JSON(), nullable=False)
        for column in ("finished_at", "requested_at", "last_error", "attempts", "lease_expires_at", "claim_token",
                       "prompt_version", "status"):
            batch.drop_column(column)
