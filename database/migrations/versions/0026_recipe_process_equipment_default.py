"""Recipe process details (fermentation, carbonation, yeast starter, water) and a
default equipment profile.

Revision ID: 0026_recipe_process
Revises: 0025_batch_review
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_recipe_process"
down_revision: str | None = "0025_batch_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipe_process_details",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "recipe_version_id",
            sa.Uuid(),
            sa.ForeignKey("recipe_versions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("fermentation", sa.JSON()),
        sa.Column("carbonation", sa.JSON()),
        sa.Column("yeast_starter", sa.JSON()),
        sa.Column("water", sa.JSON()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column(
        "equipment_profiles",
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("equipment_profiles", "is_default")
    op.drop_table("recipe_process_details")
