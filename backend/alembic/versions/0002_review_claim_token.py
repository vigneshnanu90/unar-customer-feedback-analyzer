"""Fenced worker ownership: a claim token on every claimed review row.

Revision ID: 0002_review_claim_token
Revises: 0001_initial
Create Date: 2026-12-23

Operational compatibility
- Upgrade adds a nullable column and an index; existing rows keep their state. Rows that a pre-upgrade worker is
  processing have no token: the new worker only reclaims them after their lease expires (as before), and the old
  worker's write is still accepted because it filters on state, not on the token.
- Downgrade drops the column; any row still `processing` is resumed by the old code after its lease expires.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_review_claim_token"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("review_results", sa.Column("claim_token", sa.String(36), nullable=True))
    op.create_index("ix_review_results_claim_token", "review_results", ["claim_token"])


def downgrade() -> None:
    op.drop_index("ix_review_results_claim_token", table_name="review_results")
    op.drop_column("review_results", "claim_token")
