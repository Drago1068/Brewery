"""Competition Lab: sensory targets, batches and tastings (Release 1).

A tasting holds the brewer's own notes, a panel member's, or a competition
judge's scoresheet; ``source`` says which.

Revision ID: 0017_lab_tasting
Revises: 0016_import_source_fields
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_lab_tasting"
down_revision: str | None = "0016_import_source_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid = sa.Uuid()
timestamp = sa.DateTime(timezone=True)

SECTIONS = {"aroma": 12, "appearance": 3, "flavor": 20, "mouthfeel": 5, "overall": 10}


def _base() -> list:
    return [
        sa.Column("id", uuid, nullable=False),
        sa.Column("created_at", timestamp, nullable=False),
        sa.Column("owner_id", uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "lab_sensory_targets",
        *_base(),
        sa.Column(
            "recipe_version_id",
            uuid,
            sa.ForeignKey("recipe_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("summary", sa.Text()),
        sa.Column("aroma", sa.Text()),
        sa.Column("appearance", sa.Text()),
        sa.Column("flavor", sa.Text()),
        sa.Column("mouthfeel", sa.Text()),
        sa.Column("descriptors", sa.JSON(), nullable=False),
        sa.Column("updated_at", timestamp, nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recipe_version_id"),
    )
    op.create_index("ix_lab_sensory_targets_owner_id", "lab_sensory_targets", ["owner_id"])

    op.create_table(
        "lab_batches",
        *_base(),
        sa.Column(
            "recipe_version_id",
            uuid,
            sa.ForeignKey("recipe_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("label", sa.String(160), nullable=False),
        sa.Column("brew_date", sa.Date()),
        sa.Column("og", sa.Numeric(6, 4)),
        sa.Column("fg", sa.Numeric(6, 4)),
        sa.Column("fermenter_volume_liters", sa.Numeric(10, 3)),
        sa.Column("packaged_on", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("og IS NULL OR og BETWEEN 0.990 AND 1.200", name="ck_lab_batch_og"),
        sa.CheckConstraint("fg IS NULL OR fg BETWEEN 0.980 AND 1.200", name="ck_lab_batch_fg"),
    )
    op.create_index("ix_lab_batches_owner_id", "lab_batches", ["owner_id"])
    op.create_index("ix_lab_batches_recipe_version_id", "lab_batches", ["recipe_version_id"])

    score_checks = [
        sa.CheckConstraint(
            f"{name}_score IS NULL OR {name}_score BETWEEN 0 AND {maximum}",
            name=f"ck_lab_tastings_{name}_score",
        )
        for name, maximum in SECTIONS.items()
    ]
    op.create_table(
        "lab_tastings",
        *_base(),
        sa.Column(
            "batch_id", uuid, sa.ForeignKey("lab_batches.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("tasted_on", sa.Date(), nullable=False),
        sa.Column("taster", sa.String(120), nullable=False),
        sa.Column("blind", sa.Boolean(), nullable=False),
        *[sa.Column(f"{name}_score", sa.Integer()) for name in SECTIONS],
        sa.Column("total_score", sa.Integer()),
        sa.Column("off_flavors", sa.JSON(), nullable=False),
        sa.Column("comments", sa.JSON(), nullable=False),
        sa.Column("target_match", sa.Integer()),
        sa.Column("competition", sa.String(200)),
        sa.Column("judge_rank", sa.String(60)),
        sa.Column("place", sa.String(60)),
        sa.Column("notes", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        *score_checks,
        sa.CheckConstraint(
            "total_score IS NULL OR total_score BETWEEN 0 AND 50", name="ck_lab_tastings_total"
        ),
        sa.CheckConstraint(
            "target_match IS NULL OR target_match BETWEEN 1 AND 5",
            name="ck_lab_tastings_target_match",
        ),
        sa.CheckConstraint(
            "source IN ('self', 'panel', 'competition')", name="ck_lab_tastings_source"
        ),
    )
    op.create_index("ix_lab_tastings_owner_id", "lab_tastings", ["owner_id"])
    op.create_index("ix_lab_tastings_batch_id", "lab_tastings", ["batch_id"])


def downgrade() -> None:
    op.drop_table("lab_tastings")
    op.drop_table("lab_batches")
    op.drop_table("lab_sensory_targets")
