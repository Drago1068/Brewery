"""Imported-recipe fields: source record, per-line hop alpha, optional mash targets.

Imported recipes keep their source record (e.g. BeerSmith's targets and readings)
apart from our own calculation inputs, carry the alpha acid of each hop line, and
may leave mash targets blank when the source did not record them.

Revision ID: 0016_import_source_fields
Revises: 0015_phase4_journal_media_export
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_import_source_fields"
down_revision: str | None = "0015_phase4_journal_media_export"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MASH_TARGETS = (
    ("target_mash_temperature", sa.Numeric(6, 2), "152"),
    ("target_mash_ph", sa.Numeric(4, 2), "5.40"),
    ("target_mash_gravity", sa.Numeric(5, 3), "1.050"),
)


def upgrade() -> None:
    op.add_column("recipe_versions", sa.Column("source_record", sa.JSON()))
    for name, column_type, _default in MASH_TARGETS:
        op.alter_column("recipe_versions", name, existing_type=column_type, nullable=True)
    op.add_column("recipe_ingredients", sa.Column("hop_alpha_acid_percent", sa.Numeric(6, 3)))
    op.add_column("recipe_ingredients", sa.Column("whirlpool_temperature_c", sa.Numeric(6, 2)))
    op.create_check_constraint(
        "ck_recipe_ingredient_hop_alpha_range",
        "recipe_ingredients",
        "hop_alpha_acid_percent IS NULL OR hop_alpha_acid_percent BETWEEN 0 AND 100",
    )


def downgrade() -> None:
    op.drop_constraint("ck_recipe_ingredient_hop_alpha_range", "recipe_ingredients", type_="check")
    op.drop_column("recipe_ingredients", "whirlpool_temperature_c")
    op.drop_column("recipe_ingredients", "hop_alpha_acid_percent")
    # Versions used by a brew session are immutable, and those always have targets.
    for name, column_type, default in MASH_TARGETS:
        op.execute(f"UPDATE recipe_versions SET {name} = {default} WHERE {name} IS NULL")
        op.alter_column("recipe_versions", name, existing_type=column_type, nullable=False)
    op.drop_column("recipe_versions", "source_record")
