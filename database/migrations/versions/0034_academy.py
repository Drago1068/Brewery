"""Academy: study progress per person, spaced review and a brewery's own lessons.

Placement results also get the person who took them, now that a brewery can have several.

Revision ID: 0034_academy
Revises: 0035_recipe_ideas
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034_academy"
down_revision: str | None = "0035_recipe_ideas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _base() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _owner(name: str, table: str) -> sa.Column:
    return sa.Column(
        name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    with op.batch_alter_table("education_placements") as batch:
        batch.add_column(sa.Column("account_id", sa.Uuid()))
        batch.create_foreign_key(
            "fk_education_placements_account",
            "accounts",
            ["account_id"],
            ["id"],
            ondelete="CASCADE",
        )
    op.create_index("ix_education_placements_account_id", "education_placements", ["account_id"])
    # Earlier results were taken when a brewery had one sign-in: its first member.
    op.execute(
        """
        UPDATE education_placements SET account_id = (
            SELECT m.account_id FROM brewery_members m
            WHERE m.brewery_id = education_placements.owner_id
            ORDER BY m.created_at, m.id LIMIT 1
        )
        """
    )
    op.create_table(
        "academy_tests",
        *_base(),
        _owner("account_id", "accounts"),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Integer(), nullable=False),
        sa.Column("out_of", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("by_module", sa.JSON(), nullable=False),
        sa.Column("remembered", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "kind IN ('lesson', 'module', 'exam', 'review')", name="ck_academy_tests_kind"
        ),
    )
    op.create_index("ix_academy_tests_account_id", "academy_tests", ["account_id"])
    op.create_table(
        "academy_cards",
        *_base(),
        _owner("account_id", "accounts"),
        sa.Column("question_id", sa.String(80), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("streak", sa.Integer(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "question_id"),
    )
    op.create_index("ix_academy_cards_account_id", "academy_cards", ["account_id"])
    op.create_index("ix_academy_cards_due_at", "academy_cards", ["due_at"])
    op.create_table(
        "academy_lessons",
        *_base(),
        _owner("owner_id", "users"),
        sa.Column("module_id", sa.String(40), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_title", sa.String(200), nullable=True),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_academy_lessons_owner_id", "academy_lessons", ["owner_id"])


def downgrade() -> None:
    op.drop_table("academy_lessons")
    op.drop_table("academy_cards")
    op.drop_table("academy_tests")
    op.drop_index("ix_education_placements_account_id", "education_placements")
    with op.batch_alter_table("education_placements") as batch:
        batch.drop_constraint("fk_education_placements_account", type_="foreignkey")
        batch.drop_column("account_id")
