"""Style guidelines (ranges only) for recipe checks.

Revision ID: 0020_style_guidelines
Revises: 0019_education_placement
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_style_guidelines"
down_revision: str | None = "0019_education_placement"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RANGES = {
    "og": sa.Numeric(6, 4),
    "fg": sa.Numeric(6, 4),
    "ibu": sa.Numeric(7, 2),
    "srm": sa.Numeric(7, 2),
    "abv": sa.Numeric(6, 2),
    "carbonation": sa.Numeric(5, 2),
}


def upgrade() -> None:
    columns = []
    for name, column_type in RANGES.items():
        columns += [sa.Column(f"{name}_min", column_type), sa.Column(f"{name}_max", column_type)]
    op.create_table(
        "style_guidelines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("guide", sa.String(60), nullable=False),
        sa.Column("category", sa.String(120)),
        sa.Column("code", sa.String(12)),
        *columns,
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "guide", "name"),
    )
    op.create_index("ix_style_guidelines_owner_id", "style_guidelines", ["owner_id"])


def downgrade() -> None:
    op.drop_table("style_guidelines")
