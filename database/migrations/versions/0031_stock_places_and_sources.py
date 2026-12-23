"""Where stock is kept and where it is bought: usual source and storage place per
ingredient, and a lot's own place when it is kept somewhere else.

Revision ID: 0031_stock_places
Revises: 0029_brewery_name_logo
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031_stock_places"
down_revision: str | None = "0029_brewery_name_logo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    ("ingredients", "supplier_id", "suppliers"),
    ("ingredients", "location_id", "inventory_locations"),
    ("ingredient_lots", "location_id", "inventory_locations"),
)


def upgrade() -> None:
    for table, column, target in COLUMNS:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_{column}", table, target, [column], ["id"], ondelete="SET NULL"
        )
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table, column, _target in reversed(COLUMNS):
        op.drop_index(f"ix_{table}_{column}", table_name=table)
        op.drop_constraint(f"fk_{table}_{column}", table, type_="foreignkey")
        op.drop_column(table, column)
