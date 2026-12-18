"""Batch review: star rating, written review and packaging type (Batches menu).

Revision ID: 0025_batch_review
Revises: 0024_recipe_change_note
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_batch_review"
down_revision: str | None = "0024_recipe_change_note"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_batches", sa.Column("rating", sa.Integer()))
    op.add_column("lab_batches", sa.Column("review", sa.Text()))
    op.add_column("lab_batches", sa.Column("packaging", sa.String(16)))


def downgrade() -> None:
    for column in ("packaging", "review", "rating"):
        op.drop_column("lab_batches", column)
