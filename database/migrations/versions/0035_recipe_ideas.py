"""AI recipe ideas from the inventory (a recipe is only made when the brewer saves one).

Revision ID: 0035_recipe_ideas
Revises: 0033_experiments
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035_recipe_ideas"
down_revision: str | None = "0033_experiments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipe_ideas",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("wish", sa.String(300), nullable=True),
        sa.Column("max_buy", sa.Integer(), nullable=True),
        sa.Column("ideas", sa.JSON(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recipe_ideas_owner_id", "recipe_ideas", ["owner_id"])


def downgrade() -> None:
    op.drop_table("recipe_ideas")
