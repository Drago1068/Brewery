"""Device readings for Lab batches (Tilt first) and the batch logging token.

Revision ID: 0022_lab_readings
Revises: 0021_ai_reviews
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_lab_readings"
down_revision: str | None = "0021_ai_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_batches", sa.Column("ingest_token", sa.String(64)))
    op.create_unique_constraint("uq_lab_batches_ingest_token", "lab_batches", ["ingest_token"])
    op.create_table(
        "lab_readings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "batch_id",
            sa.Uuid(),
            sa.ForeignKey("lab_batches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gravity", sa.Numeric(6, 4)),
        sa.Column("temperature_c", sa.Numeric(5, 2)),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("device", sa.String(60)),
        sa.Column("comment", sa.Text()),
        sa.Column("raw", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lab_readings_owner_id", "lab_readings", ["owner_id"])
    op.create_index("ix_lab_readings_batch_id", "lab_readings", ["batch_id"])


def downgrade() -> None:
    op.drop_table("lab_readings")
    op.drop_constraint("uq_lab_batches_ingest_token", "lab_batches", type_="unique")
    op.drop_column("lab_batches", "ingest_token")
