"""Education placement quiz results.

Revision ID: 0019_education_placement
Revises: 0018_equipment_whirlpool
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_education_placement"
down_revision: str | None = "0018_equipment_whirlpool"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "education_placements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("quiz_version", sa.String(40), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("topic_results", sa.JSON(), nullable=False),
        sa.Column("overall_level", sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "overall_level IN ('Foundations', 'Intermediate', 'Advanced')",
            name="ck_education_placement_level",
        ),
    )
    op.create_index("ix_education_placements_owner_id", "education_placements", ["owner_id"])


def downgrade() -> None:
    op.drop_table("education_placements")
