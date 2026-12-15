"""Equipment whirlpool time: boil hops keep adding bitterness while the wort stands hot.

Revision ID: 0018_equipment_whirlpool
Revises: 0017_lab_tasting
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_equipment_whirlpool"
down_revision: str | None = "0017_lab_tasting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "equipment_profiles",
        sa.Column("whirlpool_minutes", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        "ck_equipment_whirlpool_minutes",
        "equipment_profiles",
        "whirlpool_minutes BETWEEN 0 AND 240",
    )


def downgrade() -> None:
    op.drop_constraint("ck_equipment_whirlpool_minutes", "equipment_profiles", type_="check")
    op.drop_column("equipment_profiles", "whirlpool_minutes")
