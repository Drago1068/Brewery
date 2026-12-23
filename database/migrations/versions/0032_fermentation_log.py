"""Fermentation menu: which fermenter a batch is in, kept on every reading.

Revision ID: 0032_fermentation_log
Revises: 0029_brewery_name_logo
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032_fermentation_log"
down_revision: str | None = "0029_brewery_name_logo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_batches", sa.Column("fermenter", sa.String(40)))
    op.add_column("lab_readings", sa.Column("fermenter", sa.String(40)))


def downgrade() -> None:
    op.drop_column("lab_readings", "fermenter")
    op.drop_column("lab_batches", "fermenter")
