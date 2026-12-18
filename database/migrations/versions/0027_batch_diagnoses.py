"""AI batch diagnoses with a drafted next version (applied only when the brewer saves it).

Revision ID: 0027_batch_diagnoses
Revises: 0026_recipe_process
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_batch_diagnoses"
down_revision: str | None = "0026_recipe_process"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "batch_diagnoses",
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
        sa.Column(
            "recipe_version_id",
            sa.Uuid(),
            sa.ForeignKey("recipe_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("diagnosis", sa.JSON(), nullable=False),
        sa.Column("draft", sa.JSON(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column(
            "accepted_version_id",
            sa.Uuid(),
            sa.ForeignKey("recipe_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_batch_diagnoses_owner_id", "batch_diagnoses", ["owner_id"])
    op.create_index("ix_batch_diagnoses_batch_id", "batch_diagnoses", ["batch_id"])
    op.create_index(
        "ix_batch_diagnoses_recipe_version_id", "batch_diagnoses", ["recipe_version_id"]
    )


def downgrade() -> None:
    op.drop_table("batch_diagnoses")
