"""QA tasting panels (true-to-brand and triangle tests) and their responses.

Revision ID: 0028_qa_panels
Revises: 0027_batch_diagnoses
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_qa_panels"
down_revision: str | None = "0027_batch_diagnoses"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _owner() -> sa.Column:
    return sa.Column(
        "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "qa_panels",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _owner(),
        sa.Column(
            "batch_id",
            sa.Uuid(),
            sa.ForeignKey("lab_batches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("held_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="open"),
        sa.Column("pass_percent", sa.Integer(), nullable=False, server_default="80"),
        sa.Column("setup", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_qa_panels_owner_id", "qa_panels", ["owner_id"])
    op.create_index("ix_qa_panels_batch_id", "qa_panels", ["batch_id"])
    op.create_table(
        "qa_panel_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _owner(),
        sa.Column(
            "panel_id",
            sa.Uuid(),
            sa.ForeignKey("qa_panels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("taster", sa.String(120), nullable=False),
        sa.Column("seat", sa.Integer(), nullable=True),
        sa.Column("true_to_brand", sa.Boolean(), nullable=True),
        sa.Column("picked_code", sa.String(8), nullable=True),
        sa.Column("correct", sa.Boolean(), nullable=True),
        sa.Column("off_flavors", sa.JSON(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_qa_panel_responses_owner_id", "qa_panel_responses", ["owner_id"])
    op.create_index("ix_qa_panel_responses_panel_id", "qa_panel_responses", ["panel_id"])


def downgrade() -> None:
    op.drop_table("qa_panel_responses")
    op.drop_table("qa_panels")
