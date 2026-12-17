"""Short "what changed" note on each recipe version (edit saves a new version).

Revision ID: 0024_recipe_change_note
Revises: 0023_lab_brew_day
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_recipe_change_note"
down_revision: str | None = "0023_lab_brew_day"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("recipe_versions", sa.Column("change_note", sa.Text()))


def downgrade() -> None:
    op.drop_column("recipe_versions", "change_note")
