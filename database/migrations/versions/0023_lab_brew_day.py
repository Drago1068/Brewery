"""Brew-day checklist progress on Lab batches.

Revision ID: 0023_lab_brew_day
Revises: 0022_lab_readings
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_lab_brew_day"
down_revision: str | None = "0022_lab_readings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_batches", sa.Column("brew_day", sa.JSON()))


def downgrade() -> None:
    op.drop_column("lab_batches", "brew_day")
