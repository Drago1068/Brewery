"""Planned experiments: one change, two batches, a blind comparison and a decision.

Also split brew days (one wort, two fermenters) and the taster's preference on a triangle test.

Revision ID: 0033_experiments
Revises: 0032_fermentation_log
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033_experiments"
down_revision: str | None = "0032_fermentation_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _link(name: str, table: str, ondelete: str, nullable: bool = True) -> sa.Column:
    return sa.Column(
        name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete=ondelete), nullable=nullable
    )


def upgrade() -> None:
    op.create_table(
        "lab_experiments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _link("owner_id", "users", "CASCADE", nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("expectation", sa.Text(), nullable=True),
        sa.Column("change", sa.JSON(), nullable=False),
        sa.Column("design", sa.String(12), nullable=False),
        sa.Column("planned_tasters", sa.Integer(), nullable=False),
        _link("control_version_id", "recipe_versions", "RESTRICT", nullable=False),
        _link("variant_version_id", "recipe_versions", "RESTRICT", nullable=False),
        _link("control_batch_id", "lab_batches", "SET NULL"),
        _link("variant_batch_id", "lab_batches", "SET NULL"),
        sa.Column("decision", sa.String(16), nullable=True),
        sa.Column("conclusion", sa.Text(), nullable=True),
        sa.Column("decided_on", sa.Date(), nullable=True),
        _link("result_version_id", "recipe_versions", "SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("owner_id", "control_batch_id", "variant_batch_id"):
        op.create_index(f"ix_lab_experiments_{column}", "lab_experiments", [column])
    with op.batch_alter_table("lab_batches") as batch:
        batch.add_column(sa.Column("wort_share", sa.Numeric(4, 3)))
        batch.add_column(sa.Column("brewed_with_id", sa.Uuid()))
        batch.create_foreign_key(
            "fk_lab_batches_brewed_with",
            "lab_batches",
            ["brewed_with_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_lab_batches_brewed_with_id", "lab_batches", ["brewed_with_id"])
    op.add_column("qa_panel_responses", sa.Column("preference", sa.String(8)))


def downgrade() -> None:
    op.drop_column("qa_panel_responses", "preference")
    op.drop_index("ix_lab_batches_brewed_with_id", "lab_batches")
    with op.batch_alter_table("lab_batches") as batch:
        batch.drop_constraint("fk_lab_batches_brewed_with", type_="foreignkey")
        batch.drop_column("brewed_with_id")
        batch.drop_column("wort_share")
    op.drop_table("lab_experiments")
