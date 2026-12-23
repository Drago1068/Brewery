"""Brewery name and logo: replace "Brewing Platform" in the app, shared by every device.

Revision ID: 0029_brewery_name_logo
Revises: 0028_qa_panels
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029_brewery_name_logo"
down_revision: str | None = "0028_qa_panels"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("brewery_name", sa.String(60)))
    op.add_column("users", sa.Column("brewery_logo", sa.LargeBinary()))
    op.add_column("users", sa.Column("brewery_logo_version", sa.String(16)))


def downgrade() -> None:
    for column in ("brewery_logo_version", "brewery_logo", "brewery_name"):
        op.drop_column("users", column)
